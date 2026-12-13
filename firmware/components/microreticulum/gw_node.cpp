// gw_node.cpp - the Reticulum transport node: booth visitors, the uplink, announce replay.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
//
// Every booth visitor is an interface of their own, the way Python RNS's
// TCPServerInterface spawns one per client: Transport then routes to the one
// visitor a packet is for, instead of copying it to everyone at the booth.
//
// The uplink is a TCP client speaking Python RNS's TCPInterface framing (HDLC).
// QEMU has no LoRa radio, so in the emulator the uplink is how the box reaches
// the rest of the mesh. On a real box it can join a Reticulum hub on the same
// network.
//
// LoRa is RNode's air format over the Heltec's SX1262 (gw_lora.c), so the box
// is heard by RNodes on Python RNS and by other boxes. It's one more interface
// to Transport: announces from booth visitors go out over it, and paths found
// over it serve the booth.
//
// Log lines tagged "rns" that start "RNS NODE", "RNS BOOTH", "RNS UPLINK",
// "RNS LORA" or "RNS REPLAY" are a stable interface: the sim tests read them.
#include "gw_node.h"

#include <cerrno>
#include <cstring>
#include <deque>
#include <map>
#include <memory>
#include <string>
#include <vector>

#include <fcntl.h>
#include <lwip/netdb.h>
#include <lwip/sockets.h>

#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/semphr.h"
#include "freertos/task.h"
#include "nvs.h"
#include "sdkconfig.h"
#if !CONFIG_GW_SIM
#include "bootloader_random.h"
#endif

#define USTORE_USE_NOOPFS 1
#include <microStore/FileSystem.h>
#include <microStore/Adapters/NoopFileSystem.h>

#include <microReticulum/Bytes.h>
#include <microReticulum/Link.h>         // Destination.h needs the complete Link type
#include <microReticulum/Destination.h>
#include <microReticulum/Identity.h>
#include <microReticulum/Interface.h>
#include <microReticulum/Packet.h>
#include <microReticulum/Reticulum.h>
#include <microReticulum/Transport.h>
#include <microReticulum/Utilities/OS.h>

static const char *TAG = "rns";

namespace {

using RNS::Bytes;

// ---- replay -----------------------------------------------------------------------------------
// RNS 1.6 transport nodes pass on one announce per destination per hour, so a
// visitor who walks up would usually see nobody. The box remembers what it
// heard and, when a visitor connects, answers for each as if the visitor had
// sent a path request: the stack resends the cached announce to that visitor.
constexpr size_t REPLAY_MAX = 64;               // destinations remembered
constexpr double REPLAY_MAX_AGE = 6 * 3600.0;   // seconds; older ones aren't replayed

// ---- queue from the web server's task ------------------------------------------------------
enum class Ev : uint8_t { open, packet, close };
struct Item {
    Ev ev;
    int client;
    uint16_t len;
    uint8_t *data;   // malloc'd, owned by whoever holds the item
};
constexpr int QUEUE_LEN = 32;
constexpr size_t MAX_PACKET = 1064;   // larger than any Reticulum packet; bigger frames are dropped

QueueHandle_t s_queue;
SemaphoreHandle_t s_stats_lock;
gw_node_config_t s_cfg;
gw_node_stats_t s_stats;

void stats_update(void (*f)(gw_node_stats_t &))
{
    xSemaphoreTake(s_stats_lock, portMAX_DELAY);
    f(s_stats);
    xSemaphoreGive(s_stats_lock);
}

// ---- interfaces -------------------------------------------------------------------------------

class BoothClient : public RNS::InterfaceImpl {
public:
    BoothClient(int client, unsigned serial)
        : RNS::InterfaceImpl(("Booth/" + std::to_string(serial)).c_str()), _client(client)
    {
        _IN = true;
        _OUT = true;
        _bitrate = 10 * 1000 * 1000;   // WiFi: never the bottleneck, so announces aren't held back
        _online = true;
    }
    void incoming(const Bytes &data) { handle_incoming(data); }
    void gone() { _online = false; }
    int client() const { return _client; }
    std::string toString() const override { return "BoothClient[" + _name + "]"; }

protected:
    bool send_outgoing(const Bytes &data) override
    {
        // A visitor who has left can still be named by a path the stack
        // learned through them; drop quietly, as a radio would
        if (!_online || !s_cfg.booth_send) return false;
        bool ok = s_cfg.booth_send(_client, data.data(), data.size());
        if (ok) handle_outgoing(data);
        return ok;
    }

private:
    int _client;
};

// HDLC framing as Python RNS's TCPInterface uses it
constexpr uint8_t HDLC_FLAG = 0x7E, HDLC_ESC = 0x7D, HDLC_MASK = 0x20;

class Uplink : public RNS::InterfaceImpl {
public:
    Uplink(const std::string &host, int port) : RNS::InterfaceImpl("Uplink"), _host(host), _port(port)
    {
        _IN = true;
        _OUT = true;
        _bitrate = 10 * 1000 * 1000;
    }
    std::string toString() const override { return "Uplink[" + _host + ":" + std::to_string(_port) + "]"; }

protected:
    void loop() override
    {
        double now = RNS::Utilities::OS::time();
        if (_fd < 0) {
            if (now >= _retry_at) begin_connect(now);
            return;
        }
        if (_connecting) {
            fd_set w;
            FD_ZERO(&w);
            FD_SET(_fd, &w);
            timeval tv = {0, 0};
            if (select(_fd + 1, nullptr, &w, nullptr, &tv) <= 0) {
                if (now > _connect_deadline) drop("connect timed out");
                return;
            }
            int err = 0;
            socklen_t len = sizeof err;
            getsockopt(_fd, SOL_SOCKET, SO_ERROR, &err, &len);
            if (err) {
                drop(strerror(err));
                return;
            }
            _connecting = false;
            _online = true;
            ESP_LOGI(TAG, "RNS UPLINK connected %s:%d", _host.c_str(), _port);
            stats_update([](gw_node_stats_t &s) { s.uplink_online = true; });
        }
        uint8_t buf[512];
        for (;;) {
            int n = recv(_fd, buf, sizeof buf, MSG_DONTWAIT);
            if (n > 0) {
                feed(buf, n);
                continue;
            }
            if (n == 0) drop("closed by the other end");
            else if (errno != EAGAIN && errno != EWOULDBLOCK) drop(strerror(errno));
            return;
        }
    }

    bool send_outgoing(const Bytes &data) override
    {
        if (!_online || _fd < 0) return false;
        std::string frame;
        frame.reserve(data.size() + 8);
        frame.push_back((char)HDLC_FLAG);
        for (size_t i = 0; i < data.size(); i++) {
            uint8_t b = data.data()[i];
            if (b == HDLC_FLAG || b == HDLC_ESC) {
                frame.push_back((char)HDLC_ESC);
                b ^= HDLC_MASK;
            }
            frame.push_back((char)b);
        }
        frame.push_back((char)HDLC_FLAG);
        size_t sent = 0;
        int stalls = 0;
        while (sent < frame.size()) {
            int n = send(_fd, frame.data() + sent, frame.size() - sent, MSG_DONTWAIT);
            if (n > 0) {
                sent += n;
                continue;
            }
            if ((errno == EAGAIN || errno == EWOULDBLOCK) && ++stalls < 20) {
                vTaskDelay(pdMS_TO_TICKS(10));   // the peer is slow; wait up to ~200 ms in all
                continue;
            }
            drop("send failed");
            return false;
        }
        handle_outgoing(data);
        return true;
    }

private:
    void begin_connect(double now)
    {
        _retry_at = now + 5.0;
        addrinfo hints = {};
        hints.ai_family = AF_INET;
        hints.ai_socktype = SOCK_STREAM;
        addrinfo *res = nullptr;
        if (getaddrinfo(_host.c_str(), std::to_string(_port).c_str(), &hints, &res) || !res) {
            ESP_LOGW(TAG, "RNS UPLINK can't resolve %s", _host.c_str());
            return;
        }
        _fd = socket(res->ai_family, res->ai_socktype, 0);
        if (_fd >= 0) {
            fcntl(_fd, F_SETFL, fcntl(_fd, F_GETFL, 0) | O_NONBLOCK);
            int one = 1;
            setsockopt(_fd, IPPROTO_TCP, TCP_NODELAY, &one, sizeof one);
            int r = connect(_fd, res->ai_addr, res->ai_addrlen);
            if (r == 0 || errno == EINPROGRESS) {
                _connecting = true;
                _connect_deadline = now + 10.0;
            } else {
                drop(strerror(errno));
            }
        }
        freeaddrinfo(res);
    }

    void drop(const char *why)
    {
        if (_fd >= 0) close(_fd);
        bool was = _online;
        _fd = -1;
        _connecting = false;
        _online = false;
        _rx.clear();
        _in_frame = _escaped = false;
        if (was) {
            ESP_LOGW(TAG, "RNS UPLINK lost (%s), retrying", why);
            stats_update([](gw_node_stats_t &s) { s.uplink_online = false; });
        } else {
            ESP_LOGD(TAG, "RNS UPLINK connect failed (%s), retrying", why);
        }
    }

    void feed(const uint8_t *p, int n)
    {
        for (int i = 0; i < n; i++) {
            uint8_t b = p[i];
            if (b == HDLC_FLAG) {
                // A flag ends one frame and starts the next. Python RNS
                // ignores anything too short to be a packet; so do we.
                if (_in_frame && _rx.size() > 2) handle_incoming(Bytes(_rx.data(), _rx.size()));
                _rx.clear();
                _in_frame = true;
                _escaped = false;
            } else if (_in_frame) {
                if (b == HDLC_ESC) {
                    _escaped = true;
                    continue;
                }
                if (_escaped) {
                    b ^= HDLC_MASK;
                    _escaped = false;
                }
                if (_rx.size() < MAX_PACKET) _rx.push_back(b);
                else _in_frame = false;   // oversized: discard until the next flag
            }
        }
    }

    std::string _host;
    int _port;
    int _fd = -1;
    bool _connecting = false, _in_frame = false, _escaped = false;
    double _retry_at = 0, _connect_deadline = 0;
    std::vector<uint8_t> _rx;
};

// ---- the replay list --------------------------------------------------------------------------

struct Heard {
    Bytes destination;
    double at;
};
std::deque<Heard> s_heard;   // newest at the front

static uint32_t now_ms() { return (uint32_t)(esp_timer_get_time() / 1000); }

class LoRa : public RNS::InterfaceImpl {
public:
    LoRa(const gw_radio_bus_t *bus, const gw_lora_cfg_t &cfg, uint32_t seed) : RNS::InterfaceImpl("LoRa")
    {
        _IN = true;
        _OUT = true;
        _HW_MTU = GW_RNODE_MTU;
        int err = gw_lora_start(&_m, bus, &cfg, seed, now_ms());
        _online = err == GW_OK;
        if (_online && s_cfg.mesht.window_ms) {
            gw_lora_peek(&_m, &s_cfg.mesht, &_mt, now_ms());
            ESP_LOGI(TAG, "RNS LORA meshtastic visits %lus every %lus freq=%lu bw=%lu sf=%u cr=%u",
                     (unsigned long)(s_cfg.mesht.window_ms / 1000), (unsigned long)(s_cfg.mesht.every_ms / 1000),
                     (unsigned long)s_cfg.mesht.freq_hz, (unsigned long)s_cfg.mesht.bw_hz, s_cfg.mesht.sf,
                     s_cfg.mesht.cr);
        }
        _bitrate = _m.bitrate;   // Transport paces announces to a share of this
        if (_online)
            ESP_LOGI(TAG, "RNS LORA up freq=%lu bw=%lu sf=%u cr=%u dbm=%d bitrate=%lu preamble=%u",
                     (unsigned long)cfg.freq_hz, (unsigned long)cfg.bw_hz, cfg.sf, cfg.cr, cfg.tx_dbm,
                     (unsigned long)_m.bitrate, _m.preamble);
        else
            ESP_LOGE(TAG, "RNS LORA radio did not start (%d)", err);
        publish();
    }
    std::string toString() const override { return "LoRa"; }

protected:
    void loop() override
    {
        if (!_online) return;
        uint8_t buf[GW_RNODE_MTU];
        size_t n = gw_lora_poll(&_m, now_ms(), buf);
        if (n) {
            ESP_LOGI(TAG, "RNS LORA rx len=%u rssi=%d snr=%d", (unsigned)n, _m.stats.last_rssi,
                     _m.stats.last_snr_x4 / 4);
            if (s_cfg.activity) s_cfg.activity();
            handle_incoming(Bytes(buf, n));
        }
        if (_m.peeking != _was_peeking) {
            _was_peeking = _m.peeking;
            if (_m.peeking) {
                ESP_LOGI(TAG, "RNS LORA meshtastic listening");
            } else {
                unsigned direct, n = gw_mesht_nodes(&_mt, now_ms(), 3600000u, &direct);
                ESP_LOGI(TAG, "RNS LORA meshtastic back: %lu packets, %lu copies, %lu damaged; %u nodes in the last hour, %u direct",
                         (unsigned long)_mt.packets, (unsigned long)_mt.copies, (unsigned long)_mt.crc_errors, n, direct);
            }
        }
        // the hour-long counts age without any traffic, so publish every 10 s as well
        if (memcmp(&_m.stats, &_shown, sizeof _shown) != 0 || _mt.windows != _shown_windows ||
            _mt.packets + _mt.copies + _mt.crc_errors != _shown_heard || now_ms() - _published_ms > 10000)
            publish();
    }

    bool send_outgoing(const Bytes &data) override
    {
        if (!_online) return false;
        bool queued = gw_lora_send(&_m, data.data(), data.size());
        ESP_LOGI(TAG, "RNS LORA tx len=%u%s", (unsigned)data.size(), queued ? "" : " dropped (queue full)");
        if (queued) handle_outgoing(data);
        return queued;
    }

private:
    void publish()
    {
        uint32_t now = now_ms();
        _shown = _m.stats;
        _shown_windows = _mt.windows;
        _shown_heard = _mt.packets + _mt.copies + _mt.crc_errors;
        _published_ms = now;
        unsigned direct = 0, hour = gw_mesht_nodes(&_mt, now, 3600000u, &direct);
        int best = -200;
        for (unsigned i = 0; i < _mt.count; i++)
            if (now - _mt.node[i].last_ms <= 3600000u && _mt.node[i].rssi > best) best = _mt.node[i].rssi;
        xSemaphoreTake(s_stats_lock, portMAX_DELAY);
        s_stats.lora_on = _online;
        s_stats.lora = _m.stats;
        s_stats.mesht_on = _m.mt != nullptr;
        s_stats.mesht_windows = _mt.windows;
        s_stats.mesht_listened_ms = _mt.listened_ms;
        s_stats.mesht_packets = _mt.packets;
        s_stats.mesht_copies = _mt.copies;
        s_stats.mesht_crc_errors = _mt.crc_errors;
        s_stats.mesht_remembered = _mt.count;
        s_stats.mesht_hour = hour;
        s_stats.mesht_hour_direct = direct;
        s_stats.mesht_heard_any = _mt.heard_any;
        s_stats.mesht_last_ms = _mt.last_ms;
        s_stats.mesht_best_rssi = hour ? best : 0;
        xSemaphoreGive(s_stats_lock);
    }
    gw_lora_t _m{};
    gw_lora_stats_t _shown{};
    gw_mesht_t _mt{};
    bool _was_peeking = false;
    uint32_t _shown_windows = 0, _shown_heard = 0, _published_ms = 0;
};

class Listener : public RNS::AnnounceHandler {
public:
    Listener() : RNS::AnnounceHandler(nullptr) {}   // no filter: every announce
    void received_announce(const Bytes &destination, const RNS::Identity &, const Bytes &) override
    {
        double now = RNS::Utilities::OS::time();
        for (auto it = s_heard.begin(); it != s_heard.end(); ++it) {
            if (it->destination == destination) {
                s_heard.erase(it);
                break;
            }
        }
        s_heard.push_front({destination, now});
        while (s_heard.size() > REPLAY_MAX) s_heard.pop_back();
        size_t n = s_heard.size();
        xSemaphoreTake(s_stats_lock, portMAX_DELAY);
        s_stats.announces_heard = n;
        xSemaphoreGive(s_stats_lock);
    }
};

unsigned replay_to(RNS::Interface &iface)
{
    double now = RNS::Utilities::OS::time();
    unsigned n = 0;
    for (const Heard &h : s_heard) {
        if (now - h.at > REPLAY_MAX_AGE) break;   // the rest are older still
        // Only replay what the path table still holds. For an unknown
        // destination path_request would go looking for it on every other
        // interface, LoRa included, which is airtime nobody asked for.
        if (!RNS::Transport::has_path(h.destination)) continue;
        RNS::Transport::path_request(h.destination, false, iface);
        n++;
    }
    return n;
}

// ---- identity -----------------------------------------------------------------------------------

RNS::Identity load_identity()
{
    nvs_handle_t h;
    bool have_nvs = nvs_open("rns", NVS_READWRITE, &h) == ESP_OK;
    uint8_t key[64];
    size_t len = sizeof key;
    if (have_nvs && nvs_get_blob(h, "transport_id", key, &len) == ESP_OK && len == sizeof key) {
        RNS::Identity id(false);
        if (id.load_private_key(Bytes(key, sizeof key))) {
            nvs_close(h);
            memset(key, 0, sizeof key);
            ESP_LOGI(TAG, "RNS NODE identity=%s stored", id.hash().toHex().c_str());
            return id;
        }
        ESP_LOGW(TAG, "RNS NODE stored identity is damaged: making a new one");
    }
    // The ESP32's RNG is only truly random while the radio runs or the
    // bootloader's entropy source is on. This identity lives forever, so make
    // sure (README "Must do before the first real identity is made").
#if !CONFIG_GW_SIM
    bootloader_random_enable();
#endif
    RNS::Identity id(true);
#if !CONFIG_GW_SIM
    bootloader_random_disable();
#endif
    Bytes prv = id.get_private_key();
    if (have_nvs && prv.size() == 64) {
        nvs_set_blob(h, "transport_id", prv.data(), prv.size());
        nvs_commit(h);
    }
    if (have_nvs) nvs_close(h);
    ESP_LOGI(TAG, "RNS NODE identity=%s new%s", id.hash().toHex().c_str(), have_nvs ? "" : " (not saved: no NVS)");
    return id;
}

// ---- the node --------------------------------------------------------------------------------

struct Visitor {
    BoothClient *impl;
    RNS::Interface iface;
};

void open_client(std::map<int, Visitor> &visitors, int client, unsigned &serial)
{
    auto old = visitors.find(client);
    if (old != visitors.end()) {   // a socket number reused before its close arrived
        old->second.impl->gone();
        RNS::Transport::deregister_interface(old->second.iface);
        visitors.erase(old);
    }
    auto *impl = new BoothClient(client, ++serial);
    RNS::Interface iface(impl);   // takes ownership
    iface.mode(RNS::Type::Interface::MODE_GATEWAY);   // find paths for visitors, like a WiFi gateway
    RNS::Transport::register_interface(iface);
    visitors.emplace(client, Visitor{impl, iface});
    unsigned replayed = replay_to(iface);
    size_t open = visitors.size();
    ESP_LOGI(TAG, "RNS BOOTH open n=%u visitors=%u replay=%u", serial, (unsigned)open, replayed);
    xSemaphoreTake(s_stats_lock, portMAX_DELAY);
    s_stats.booth_clients = open;
    s_stats.replays += replayed;
    xSemaphoreGive(s_stats_lock);
}

void close_client(std::map<int, Visitor> &visitors, int client)
{
    auto it = visitors.find(client);
    if (it == visitors.end()) return;   // not a booth socket (a page or status request)
    it->second.impl->gone();
    RNS::Transport::deregister_interface(it->second.iface);
    visitors.erase(it);
    size_t open = visitors.size();
    ESP_LOGI(TAG, "RNS BOOTH close visitors=%u", (unsigned)open);
    xSemaphoreTake(s_stats_lock, portMAX_DELAY);
    s_stats.booth_clients = open;
    xSemaphoreGive(s_stats_lock);
}

}  // namespace

// ---- C interface ------------------------------------------------------------------------------

static bool enqueue(Ev ev, int client, const uint8_t *data, size_t len)
{
    if (!s_queue) return false;
    Item it = {ev, client, 0, nullptr};
    if (data && len) {
        if (len > MAX_PACKET) return false;
        it.data = (uint8_t *)malloc(len);
        if (!it.data) return false;
        memcpy(it.data, data, len);
        it.len = (uint16_t)len;
    }
    // open and close must not be lost, or the node's view of who is
    // connected goes wrong: wait a little for room. Packets just drop.
    TickType_t wait = ev == Ev::packet ? 0 : pdMS_TO_TICKS(500);
    if (xQueueSend(s_queue, &it, wait) != pdTRUE) {
        free(it.data);
        return false;
    }
    return true;
}

extern "C" bool gw_booth_open(int client) { return enqueue(Ev::open, client, nullptr, 0); }
extern "C" bool gw_booth_packet(int client, const uint8_t *data, size_t len)
{
    return len > 0 && enqueue(Ev::packet, client, data, len);
}
extern "C" void gw_booth_close(int client) { enqueue(Ev::close, client, nullptr, 0); }

extern "C" void gw_node_stats(gw_node_stats_t *out)
{
    if (!s_stats_lock) {
        *out = {};
        return;
    }
    xSemaphoreTake(s_stats_lock, portMAX_DELAY);
    *out = s_stats;
    xSemaphoreGive(s_stats_lock);
}

extern "C" void gw_node_run(const gw_node_config_t *cfg)
{
    s_cfg = *cfg;
    s_stats_lock = xSemaphoreCreateMutex();
    static RNS::Reticulum reticulum({RNS::Type::NONE});
    static RNS::Interface uplink({RNS::Type::NONE});
    std::map<int, Visitor> visitors;
    unsigned serial = 0;

    try {
        // Nothing but the identity is kept across reboots yet: the stack gets
        // a filesystem that stores nothing, and keeps its tables in RAM.
        static microStore::FileSystem fs{microStore::Adapters::NoopFileSystem()};
        RNS::Utilities::OS::register_filesystem(fs);

        static RNS::Identity identity = load_identity();
        RNS::Transport::identity(identity);

        if (cfg->uplink_host && *cfg->uplink_host) {
            uplink = new Uplink(cfg->uplink_host, cfg->uplink_port);
            uplink.mode(RNS::Type::Interface::MODE_FULL);
            RNS::Transport::register_interface(uplink);
        }
        if (cfg->radio && cfg->lora.freq_hz) {
            static RNS::Interface lora({RNS::Type::NONE});
            lora = new LoRa(cfg->radio, cfg->lora, cfg->lora_seed);
            lora.mode(RNS::Type::Interface::MODE_FULL);
            RNS::Transport::register_interface(lora);
        } else {
            ESP_LOGI(TAG, "RNS LORA off (%s)", cfg->radio ? "no frequency set: GW_LORA_FREQ_HZ" : "no radio");
        }
        RNS::Transport::register_announce_handler(std::make_shared<Listener>());

        reticulum = RNS::Reticulum();
        reticulum.transport_enabled(true);
        // Each of these would announce a destination of the box's own, and an
        // announce stamp takes minutes to mine on this chip. Not needed yet.
        reticulum.probe_destination_enabled(false);
        reticulum.remote_management_enabled(false);
        reticulum.start();
    } catch (const std::exception &e) {
        ESP_LOGE(TAG, "RNS NODE failed to start: %s", e.what());
        vTaskDelete(NULL);
        return;
    }

    xSemaphoreTake(s_stats_lock, portMAX_DELAY);
    s_stats.running = true;
    snprintf(s_stats.identity, sizeof s_stats.identity, "%s", RNS::Transport::identity().hash().toHex().c_str());
    xSemaphoreGive(s_stats_lock);
    s_queue = xQueueCreate(QUEUE_LEN, sizeof(Item));
    ESP_LOGI(TAG, "RNS NODE up uplink=%s:%d", cfg->uplink_host && *cfg->uplink_host ? cfg->uplink_host : "none",
             cfg->uplink_port);

    for (;;) {
        // Wait up to one tick for the web server, then take everything queued
        Item it;
        TickType_t wait = 1;
        while (xQueueReceive(s_queue, &it, wait) == pdTRUE) {
            wait = 0;
            try {
                if (it.ev == Ev::open) {
                    open_client(visitors, it.client, serial);
                } else if (it.ev == Ev::close) {
                    close_client(visitors, it.client);
                } else {
                    auto v = visitors.find(it.client);
                    if (v != visitors.end()) {
                        if (s_cfg.activity) s_cfg.activity();
                        v->second.impl->incoming(Bytes(it.data, it.len));
                    }
                }
            } catch (const std::exception &e) {
                ESP_LOGW(TAG, "RNS BOOTH dropped a packet: %s", e.what());
            }
            free(it.data);
        }
        try {
            reticulum.loop();
        } catch (const std::exception &e) {
            ESP_LOGW(TAG, "RNS NODE loop: %s", e.what());
        }
    }
}

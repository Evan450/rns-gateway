// net.c - the network side: the booth's page, its WebSocket, and the status page.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
//
// On the real board the network is the booth's own WiFi access point: open,
// no internet behind it. In QEMU, which has no WiFi, it is the emulated
// OpenCores Ethernet MAC, reaching the PC through QEMU's user-mode NAT.
// Everything above that - the web server, the DNS - is the same code.
//
// One web server does everything:
//   /ws        the booth's WebSocket: one Reticulum packet per binary message (visitors.c)
//   /status    the box's health, as JSON
//   /<file>    the booth page, gzipped in flash (booth_files.c, from pack_booth.py)
//   anything else redirects to /
//
// How a phone finds the page (a captive portal): DHCP hands out the box as
// the DNS server and, per RFC 8910, the page's URL in option 114. The DNS
// answers every name with the box (gw_dns.c), so the phone's connectivity
// check lands on the web server, gets a redirect instead of the answer it
// expected, and the phone opens the booth page as a sign-in sheet.
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <unistd.h>
#include "lwip/sockets.h"
#include "esp_event.h"
#include "esp_http_server.h"
#include "esp_log.h"
#include "esp_netif.h"
#include "esp_timer.h"
#include "sdkconfig.h"
#include "booth_files.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "gw_app.h"
#include "gw_dns.h"
#include "gw_node.h"
#include "visitors.h"
#if CONFIG_ETH_USE_OPENETH
#include "esp_eth.h"
#include "esp_eth_mac_openeth.h"
#else
#include "esp_wifi.h"
#endif

static const char *TAG = "gw";
static httpd_handle_t s_http;
static volatile bool s_stopped;   // shutting down: a late DHCP lease must not restart the server
static volatile uint32_t s_ip;    // the box's IPv4 address, network order: what DNS answers
static int s_dns_sock = -1;
static unsigned s_dns_answered;

// ---- the booth page --------------------------------------------------------------------------

static const gw_booth_file_t *find_file(const char *uri)
{
    char path[96];
    size_t n = strcspn(uri, "?#");   // the page passes options in the query (?crypto=...)
    if (n >= sizeof path) return NULL;
    memcpy(path, uri, n);
    path[n] = 0;
    if (!strcmp(path, "/")) strcpy(path, "/index.html");
    for (unsigned i = 0; i < gw_booth_nfiles; i++)
        if (!strcmp(gw_booth_files[i].path, path)) return &gw_booth_files[i];
    return NULL;
}

static esp_err_t page_get(httpd_req_t *req)
{
    gw_visitors_keep_seats(req->handle);
    const gw_booth_file_t *f = find_file(req->uri);
    if (!f) {
        // Unknown paths (including the probes phones send to detect a
        // captive portal) go to the booth. A redirect rather than the page
        // itself, so the page's relative links resolve from the root.
        httpd_resp_set_status(req, "302 Found");
        httpd_resp_set_hdr(req, "Location", "/");
        httpd_resp_set_hdr(req, "Cache-Control", "no-store");
        return httpd_resp_send(req, NULL, 0);
    }
    gw_net_use();   // not for the probes above: a phone in a pocket sends those all day
    char inm[24];
    httpd_resp_set_hdr(req, "ETag", f->etag);
    // no-cache means "check first": a returning visitor revalidates and gets
    // a 304. The page's scripts are good for a minute without asking, because
    // minting an address starts a worker per core and each loads three of them.
    httpd_resp_set_hdr(req, "Cache-Control", !strcmp(f->path, "/index.html") ? "no-cache" : "max-age=60");
    if (httpd_req_get_hdr_value_str(req, "If-None-Match", inm, sizeof inm) == ESP_OK && !strcmp(inm, f->etag)) {
        httpd_resp_set_status(req, "304 Not Modified");
        return httpd_resp_send(req, NULL, 0);
    }
    // Every browser that can run the page accepts gzip, so only the gzipped
    // copy is stored
    httpd_resp_set_type(req, f->type);
    httpd_resp_set_hdr(req, "Content-Encoding", "gzip");
    return httpd_resp_send(req, (const char *)f->gz, f->len);
}

// ---- connections (the booth's WebSocket is in visitors.c) --------------------------------------

static esp_err_t sock_opened(httpd_handle_t hd, int fd)
{
    gw_visitors_keep_seats(hd);
    return httpd_sess_set_send_override(hd, fd, gw_visitors_send);
}

// Every socket the server closes passes through here, booth or not. Setting
// close_fn means closing is ours.
static void sock_closed(httpd_handle_t hd, int fd)
{
    (void)hd;
    gw_visitors_closed(fd);
    close(fd);
}

// ---- status ----------------------------------------------------------------------------------

static esp_err_t status_get(httpd_req_t *req)
{
    gw_visitors_keep_seats(req->handle);
    gw_activity();
    gw_status_t s;
    gw_status_get(&s);
    gw_node_stats_t ns;
    gw_node_stats(&ns);
    char body[1800];
    int n = snprintf(body, sizeof body,
        "{\"boots\":%lu,\"uptime_ms\":%lu,\"last_poweroff\":\"%s\",\"power\":\"%s\","
        "\"charge\":\"%s\",\"faults\":%lu,\"button_presses\":%lu,\"requests\":%lu",
        (unsigned long)s.boots, (unsigned long)s.uptime_ms, s.last_poweroff ? s.last_poweroff : "?",
        gw_power_state_name(s.power_state), gw_charge_name(s.charge), (unsigned long)s.faults,
        (unsigned long)s.button_presses, (unsigned long)s.requests);
    if (s.have_ina)
        n += snprintf(body + n, sizeof body - n,
                      ",\"battery_v\":%.3f,\"current_a\":%.5f,\"charge_c\":%.3f,\"die_c\":%.2f",
                      s.ina.vbus_v, s.ina.current_a, s.ina.charge_c, s.ina.die_c);
    unsigned dropped, gone, offs;
    gw_visitors_counts(&dropped, &gone);
    bool relay = gw_wifi_managed(&offs);
    n += snprintf(body + n, sizeof body - n,
                  ",\"net\":{\"dns_answered\":%u,\"stations\":%d,\"booth_dropped\":%u,\"booth_gone\":%u,"
                  "\"profile\":\"%s\",\"wifi_offs\":%u}",
                  s_dns_answered, gw_net_stations(), dropped, gone, relay ? "relay" : "gateway", offs);
    gw_sd_status_t sd;
    gw_sd_status(&sd);
    n += snprintf(body + n, sizeof body - n,
                  ",\"sd\":{\"card\":%s,\"powered\":%s,\"mounted\":%s,\"size_mb\":%lu,\"free_mb\":%lu,"
                  "\"name\":\"%s\",\"khz\":%d,\"error\":%d}",
                  sd.card_in ? "true" : "false", sd.powered ? "true" : "false",
                  sd.mounted ? "true" : "false", (unsigned long)sd.size_mb, (unsigned long)sd.free_mb,
                  sd.name, sd.khz, sd.error);
    n += snprintf(body + n, sizeof body - n,
                  ",\"rns\":{\"running\":%s,\"identity\":\"%s\",\"uplink\":%s,\"visitors\":%u,"
                  "\"announces_heard\":%u,\"replays\":%u}",
                  ns.running ? "true" : "false", ns.identity, ns.uplink_online ? "true" : "false",
                  ns.booth_clients, ns.announces_heard, ns.replays);
    n += snprintf(body + n, sizeof body - n,
                  ",\"lora\":{\"on\":%s,\"tx_packets\":%lu,\"tx_frames\":%lu,\"rx_frames\":%lu,"
                  "\"rx_packets\":%lu,\"crc_errors\":%lu,\"dropped\":%lu,\"tx_timeouts\":%lu,"
                  "\"chip_errors\":%lu,\"rssi\":%d,\"snr\":%.2f}",
                  ns.lora_on ? "true" : "false", (unsigned long)ns.lora.tx_packets,
                  (unsigned long)ns.lora.tx_frames, (unsigned long)ns.lora.rx_frames,
                  (unsigned long)ns.lora.rx_packets, (unsigned long)ns.lora.rx_crc_errors,
                  (unsigned long)ns.lora.tx_dropped, (unsigned long)ns.lora.tx_timeouts,
                  (unsigned long)ns.lora.chip_errors, ns.lora.last_rssi, ns.lora.last_snr_x4 / 4.0);
    // Meshtastic nodes heard on the radio's visits to its channel; last_heard_s is -1 for never
    long ago = ns.mesht_heard_any ? (long)(((uint32_t)(esp_timer_get_time() / 1000) - ns.mesht_last_ms) / 1000) : -1;
    n += snprintf(body + n, sizeof body - n,
                  ",\"meshtastic\":{\"listening\":%s,\"visits\":%lu,\"listened_s\":%lu,\"packets\":%lu,"
                  "\"relayed_copies\":%lu,\"damaged\":%lu,\"nodes_remembered\":%u,\"nodes_last_hour\":%u,"
                  "\"in_range_last_hour\":%u,\"best_rssi\":%d,\"last_heard_s\":%ld}",
                  ns.mesht_on ? "true" : "false", (unsigned long)ns.mesht_windows,
                  (unsigned long)(ns.mesht_listened_ms / 1000), (unsigned long)ns.mesht_packets,
                  (unsigned long)ns.mesht_copies, (unsigned long)ns.mesht_crc_errors, ns.mesht_remembered,
                  ns.mesht_hour, ns.mesht_hour_direct, ns.mesht_best_rssi, ago);
    snprintf(body + n, sizeof body - n, "}\n");
    httpd_resp_set_type(req, "application/json");
    httpd_resp_set_hdr(req, "Cache-Control", "no-store");
    return httpd_resp_sendstr(req, body);
}

// ---- server ----------------------------------------------------------------------------------

static void start_http(void)
{
    if (s_http || s_stopped) return;
    httpd_config_t cfg = HTTPD_DEFAULT_CONFIG();
    cfg.uri_match_fn = httpd_uri_match_wildcard;
    cfg.max_open_sockets = GW_WEB_SOCKETS;
    cfg.lru_purge_enable = true;   // when full, the longest-idle connection makes room
    cfg.open_fn = sock_opened;
    cfg.close_fn = sock_closed;
    // A phone that left without a word is found after a minute and a half of silence
    cfg.keep_alive_enable = true;
    cfg.keep_alive_idle = 60;
    cfg.keep_alive_interval = 10;
    cfg.keep_alive_count = 3;
    cfg.max_uri_handlers = 4;
    cfg.stack_size = 6144;         // the WebSocket handler keeps a packet buffer on it
    if (httpd_start(&s_http, &cfg) != ESP_OK) {
        ESP_LOGE(TAG, "NET http server failed to start");
        return;
    }
    // Matched in this order, so the catch-all goes last
    gw_visitors_start(s_http);
    httpd_uri_t status = {.uri = "/status", .method = HTTP_GET, .handler = status_get};
    httpd_uri_t page = {.uri = "/*", .method = HTTP_GET, .handler = page_get};
    httpd_register_uri_handler(s_http, &status);
    httpd_register_uri_handler(s_http, &page);
    ESP_LOGI(TAG, "NET booth page: %u files, %u bytes before gzip", gw_booth_nfiles, gw_booth_raw_bytes);
}

// ---- DNS ---------------------------------------------------------------------------------------

static void dns_task(void *arg)
{
    (void)arg;
    uint8_t q[GW_DNS_MAX], r[GW_DNS_MAX];
    for (;;) {
        struct sockaddr_in from;
        socklen_t fl = sizeof from;
        int n = recvfrom(s_dns_sock, q, sizeof q, 0, (struct sockaddr *)&from, &fl);
        if (n < 0) {
            if (s_stopped) break;
            vTaskDelay(pdMS_TO_TICKS(100));
            continue;
        }
        size_t len = gw_dns_reply(q, (size_t)n, s_ip, r, sizeof r);
        if (len && sendto(s_dns_sock, r, len, 0, (struct sockaddr *)&from, fl) == (int)len)
            s_dns_answered++;
    }
    vTaskDelete(NULL);
}

static void start_dns(void)
{
    if (s_dns_sock >= 0 || s_stopped) return;
    int s = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
    struct sockaddr_in a = {.sin_family = AF_INET, .sin_port = htons(53), .sin_addr.s_addr = htonl(INADDR_ANY)};
    if (s < 0 || bind(s, (struct sockaddr *)&a, sizeof a) < 0) {
        ESP_LOGE(TAG, "NET dns failed to start");
        if (s >= 0) close(s);
        return;
    }
    s_dns_sock = s;
    xTaskCreate(dns_task, "dns", 3072, NULL, 4, NULL);
    ESP_LOGI(TAG, "NET dns answering every name with " IPSTR, IP2STR((esp_ip4_addr_t *)&s_ip));
}

// ---- the link underneath ------------------------------------------------------------------------

static atomic_uint s_uses;

void gw_net_use(void) { atomic_fetch_add(&s_uses, 1); }

bool gw_net_used(void)
{
    static unsigned seen;   // only the relay profile's task asks
    unsigned now = atomic_load(&s_uses);
    bool used = now != seen || gw_visitors_count() > 0;
    seen = now;
    return used;
}

#if CONFIG_ETH_USE_OPENETH

static volatile bool s_deaf;

int gw_net_stations(void) { return -1; }   // no access point in the emulator

// In place of WiFi going off, the box stops hearing. Stopping Ethernet itself
// won't do: after a restart, ESP-IDF's driver for QEMU's network card waits on
// the wrong receive buffer.
void gw_net_wifi(bool up) { s_deaf = !up; }

static esp_err_t from_eth(esp_eth_handle_t eth, uint8_t *frame, uint32_t len, void *netif)
{
    if (!s_deaf) return esp_netif_receive(netif, frame, len, NULL);
    free(frame);
    return ESP_OK;
}

static void got_ip(void *arg, esp_event_base_t base, int32_t id, void *data)
{
    ip_event_got_ip_t *e = data;
    s_ip = e->ip_info.ip.addr;
    ESP_LOGI(TAG, "NET ip=" IPSTR, IP2STR(&e->ip_info.ip));
    start_http();
    start_dns();
}

#else   // the booth's WiFi access point

static esp_netif_t *s_ap;
static volatile int s_stations;
static char s_portal_uri[32];   // DHCP option 114 keeps a pointer to it, so it must outlive the call

int gw_net_stations(void) { return s_stations; }

static void wifi_event(void *arg, esp_event_base_t base, int32_t id, void *data)
{
    if (id == WIFI_EVENT_AP_STACONNECTED) {
        s_stations++;
        gw_net_use();
        ESP_LOGI(TAG, "NET wifi join stations=%d", s_stations);
    } else if (id == WIFI_EVENT_AP_STADISCONNECTED) {
        if (s_stations > 0) s_stations--;
        ESP_LOGI(TAG, "NET wifi leave stations=%d", s_stations);
    } else if (id == WIFI_EVENT_AP_STOP) {
        s_stations = 0;
    }
}

void gw_net_wifi(bool up)
{
    if (s_stopped || !s_ap) return;
    esp_err_t err = up ? esp_wifi_start() : esp_wifi_stop();   // its settings stay
    if (err) ESP_LOGE(TAG, "NET wifi %s failed (%s)", up ? "start" : "stop", esp_err_to_name(err));
}

static void start_ap(void)
{
    s_ap = esp_netif_create_default_wifi_ap();
    wifi_init_config_t init = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&init));
    ESP_ERROR_CHECK(esp_wifi_set_storage(WIFI_STORAGE_RAM));   // the settings come from Kconfig, not NVS
    ESP_ERROR_CHECK(esp_event_handler_register(WIFI_EVENT, ESP_EVENT_ANY_ID, wifi_event, NULL));

    wifi_config_t ap = {.ap = {
        .channel = CONFIG_GW_WIFI_CHANNEL,
        .authmode = WIFI_AUTH_OPEN,   // a public booth: no password to hand out
        .max_connection = CONFIG_GW_WIFI_MAX_STATIONS,
        .beacon_interval = 100,
    }};
    size_t n = strlen(CONFIG_GW_WIFI_SSID);
    if (n > sizeof ap.ap.ssid) n = sizeof ap.ap.ssid;
    memcpy(ap.ap.ssid, CONFIG_GW_WIFI_SSID, n);
    ap.ap.ssid_len = (uint8_t)n;
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_AP));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_AP, &ap));

    // DHCP: the box is the DNS server, and the page's URL rides in option 114.
    esp_netif_ip_info_t ip;
    ESP_ERROR_CHECK(esp_netif_get_ip_info(s_ap, &ip));
    s_ip = ip.ip.addr;
    snprintf(s_portal_uri, sizeof s_portal_uri, "http://" IPSTR "/", IP2STR(&ip.ip));
    esp_netif_dhcps_stop(s_ap);
    esp_netif_dns_info_t dns = {.ip = {.u_addr.ip4 = ip.ip, .type = ESP_IPADDR_TYPE_V4}};
    ESP_ERROR_CHECK(esp_netif_set_dns_info(s_ap, ESP_NETIF_DNS_MAIN, &dns));
    uint8_t offer_dns = 1;   // any nonzero byte sets OFFER_DNS: hand our DNS server out
    ESP_ERROR_CHECK(esp_netif_dhcps_option(s_ap, ESP_NETIF_OP_SET, ESP_NETIF_DOMAIN_NAME_SERVER,
                                           &offer_dns, sizeof offer_dns));
    ESP_ERROR_CHECK(esp_netif_dhcps_option(s_ap, ESP_NETIF_OP_SET, ESP_NETIF_CAPTIVEPORTAL_URI,
                                           s_portal_uri, strlen(s_portal_uri)));
    ESP_ERROR_CHECK(esp_netif_dhcps_start(s_ap));

    ESP_ERROR_CHECK(esp_wifi_start());
    ESP_LOGI(TAG, "NET wifi ap ssid=\"%s\" channel=%d ip=" IPSTR " portal=%s", CONFIG_GW_WIFI_SSID,
             CONFIG_GW_WIFI_CHANNEL, IP2STR(&ip.ip), s_portal_uri);
    start_http();
    start_dns();
}
#endif

void gw_net_start(void)
{
#if CONFIG_ETH_USE_OPENETH
    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    esp_netif_config_t ncfg = ESP_NETIF_DEFAULT_ETH();
    esp_netif_t *netif = esp_netif_new(&ncfg);

    eth_mac_config_t mac_cfg = ETH_MAC_DEFAULT_CONFIG();
    eth_phy_config_t phy_cfg = ETH_PHY_DEFAULT_CONFIG();
    phy_cfg.autonego_timeout_ms = 100;
    esp_eth_mac_t *mac = esp_eth_mac_new_openeth(&mac_cfg);
    esp_eth_phy_t *phy = esp_eth_phy_new_generic(&phy_cfg);
    esp_eth_config_t cfg = ETH_DEFAULT_CONFIG(mac, phy);
    esp_eth_handle_t eth = NULL;
    ESP_ERROR_CHECK(esp_eth_driver_install(&cfg, &eth));
    ESP_ERROR_CHECK(esp_netif_attach(netif, esp_eth_new_netif_glue(eth)));
    ESP_ERROR_CHECK(esp_event_handler_register(IP_EVENT, IP_EVENT_ETH_GOT_IP, got_ip, NULL));
    ESP_ERROR_CHECK(esp_eth_update_input_path(eth, from_eth, netif));
    ESP_ERROR_CHECK(esp_eth_start(eth));
#else
    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    start_ap();
#endif
}

void gw_net_stop(void)
{
    s_stopped = true;
    gw_visitors_stop();
    if (s_http) {
        httpd_stop(s_http);
        s_http = NULL;
        ESP_LOGI(TAG, "NET http stopped");
    }
    if (s_dns_sock >= 0) {
        shutdown(s_dns_sock, SHUT_RDWR);
        close(s_dns_sock);   // the DNS task sees the error and ends
        s_dns_sock = -1;
    }
}

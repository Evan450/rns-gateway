// visitors.c - the booth's WebSockets: who is connected, and what is waiting to go out to them.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
//
// One web server serves every phone, one at a time, so anything that makes it
// wait makes everybody wait. Three rules keep one phone from costing the rest:
//
//   A queue of our own. The server takes jobs from other tasks six at a time
//   and refuses the rest, and it takes none while it's sending a page. A new
//   visitor gets up to 64 announces at once, so packets wait here instead, one
//   job sends them all, and they also go out while a page waits for a slow
//   phone.
//
//   Never wait long. A phone that walked out of range still looks connected,
//   but takes nothing. The first packet it doesn't take waits STALL_WAIT_MS,
//   later ones are dropped at once, as a radio would drop them, and after
//   STALL_CLOSE_MS the connection is closed. Someone who has left with nothing
//   being sent to them is found by TCP keepalive (net.c).
//
//   Visitors keep their seats. When every connection is in use, the server
//   closes the one idle the longest. That would be the visitor waiting quietly
//   for a reply, not the connections browsers leave open after loading a page,
//   so visitors are marked as used whenever anyone else is served.
//
// Everything here except gw_net_booth_send() runs in the web server's task.
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <unistd.h>
#include "esp_http_server.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "gw_app.h"
#include "gw_node.h"
#include "lwip/sockets.h"
#include "visitors.h"

static const char *TAG = "gw";

#define PACKET_MAX 1100       // no Reticulum packet is bigger: anything over it isn't a booth client
#define QUEUE_PACKETS 96
#define QUEUE_BYTES 32768
#define STALL_WAIT_MS 250
#define STALL_CLOSE_MS 10000
#define PAGE_WAIT_MS 5000     // a page, per piece of it; ESP-IDF's own default

typedef struct tx {
    struct tx *next;
    int fd;
    uint16_t len;
    uint8_t frame[];          // the WebSocket header and the packet, sent in one piece
} tx_t;

typedef struct {
    bool used, stalled, closing;
    int fd;
    uint32_t stalled_at;
} visitor_t;

static visitor_t s_visitors[GW_WEB_SOCKETS];
static httpd_handle_t s_server;
static portMUX_TYPE s_mux = portMUX_INITIALIZER_UNLOCKED;   // guards the queue
static tx_t *s_head, *s_tail;
static unsigned s_packets, s_bytes;
static bool s_job;            // the server has been asked to run drain()
static unsigned s_dropped, s_gone;

static visitor_t *find(int fd)
{
    for (int i = 0; i < GW_WEB_SOCKETS; i++)
        if (s_visitors[i].used && s_visitors[i].fd == fd) return &s_visitors[i];
    return NULL;
}

static bool takes_data(int fd, uint32_t wait_ms)
{
    // lwIP calls a socket writable when over half its send buffer is free, 2.8 KB,
    // so a whole packet then goes in without waiting
    fd_set w;
    FD_ZERO(&w);
    FD_SET(fd, &w);
    struct timeval tv = {.tv_sec = wait_ms / 1000, .tv_usec = (wait_ms % 1000) * 1000};
    return select(fd + 1, NULL, &w, NULL, &tv) > 0;
}

static void hang_up(visitor_t *v)
{
    // Closing normally would keep their unsent data, and retry it, for minutes
    struct linger now = {.l_onoff = 1, .l_linger = 0};
    setsockopt(v->fd, SOL_SOCKET, SO_LINGER, &now, sizeof now);
    // The server then finds the connection ended and clears it up itself. Not
    // httpd_sess_trigger_close(): it leaves the server a message to close this
    // seat, and by the time that's read a newcomer may be sitting in it.
    shutdown(v->fd, SHUT_RDWR);
    v->closing = true;
    s_gone++;
}

static bool deliver(visitor_t *v, const tx_t *t)
{
    if (!takes_data(v->fd, v->stalled ? 0 : STALL_WAIT_MS)) {
        uint32_t now = gw_now_ms();
        if (!v->stalled) {
            v->stalled = true;
            v->stalled_at = now;
        } else if (now - v->stalled_at > STALL_CLOSE_MS) {
            ESP_LOGW(TAG, "NET booth: a visitor stopped taking data, hanging up");
            hang_up(v);
        }
        return false;
    }
    v->stalled = false;
    if (send(v->fd, t->frame, t->len, 0) == t->len) return true;
    hang_up(v);   // broken, or half a frame went out: nothing after it would make sense
    return false;
}

// Send everything waiting. `job` is true in the job the server was asked to run:
// once that finds nothing left, the next packet has to ask again.
static void pump(bool job)
{
    for (;;) {
        taskENTER_CRITICAL(&s_mux);
        tx_t *t = s_head;
        if (t) {
            s_head = t->next;
            if (!s_head) s_tail = NULL;
            s_packets--;
            s_bytes -= t->len;
        } else if (job) {
            s_job = false;
        }
        taskEXIT_CRITICAL(&s_mux);
        if (!t) return;
        visitor_t *v = find(t->fd);   // gone since? then so is the packet
        if (v && !v->closing && !deliver(v, t)) s_dropped++;
        free(t);
    }
}

static void drain(void *arg)
{
    (void)arg;
    pump(true);
}

// How the server sends anything of its own, pages above all. Its usual way is
// to wait up to 5 s for a slow phone and do nothing else; here the visitors'
// packets go out while it waits.
int gw_visitors_send(httpd_handle_t server, int fd, const char *buf, size_t len, int flags)
{
    (void)server;
    if (!buf) return HTTPD_SOCK_ERR_INVALID;
    uint32_t start = gw_now_ms();
    while (!takes_data(fd, 50)) {
        if (gw_now_ms() - start > PAGE_WAIT_MS) return HTTPD_SOCK_ERR_TIMEOUT;
        pump(false);
    }
    int n = send(fd, buf, len, flags | MSG_DONTWAIT);   // what fits; the server sends the rest next
    return n >= 0 ? n : HTTPD_SOCK_ERR_FAIL;
}

bool gw_net_booth_send(int client, const uint8_t *data, size_t len)
{
    httpd_handle_t server = s_server;
    if (!server || !len || len > PACKET_MAX) return false;
    size_t head = len < 126 ? 2 : 4;
    tx_t *t = malloc(sizeof *t + head + len);
    if (!t) return false;
    t->next = NULL;
    t->fd = client;
    t->len = (uint16_t)(head + len);
    t->frame[0] = 0x82;       // a whole binary message
    if (head == 2) {
        t->frame[1] = (uint8_t)len;
    } else {
        t->frame[1] = 126;
        t->frame[2] = (uint8_t)(len >> 8);
        t->frame[3] = (uint8_t)len;
    }
    memcpy(t->frame + head, data, len);

    taskENTER_CRITICAL(&s_mux);
    bool room = s_packets < QUEUE_PACKETS && s_bytes + t->len <= QUEUE_BYTES;
    bool ask = room && !s_job;
    if (room) {
        if (s_tail) s_tail->next = t;
        else s_head = t;
        s_tail = t;
        s_packets++;
        s_bytes += t->len;
        s_job = true;
    } else {
        s_dropped++;
    }
    taskEXIT_CRITICAL(&s_mux);
    if (!room) {
        free(t);
        return false;
    }
    for (int tries = 0; ask && httpd_queue_work(server, drain, NULL) != ESP_OK; tries++) {
        if (tries == 10) {    // the server has six other jobs waiting: the next packet asks again
            taskENTER_CRITICAL(&s_mux);
            s_job = false;
            taskEXIT_CRITICAL(&s_mux);
            break;
        }
        vTaskDelay(1);
    }
    return true;
}

// ---- the WebSocket ---------------------------------------------------------------------------

// ESP-IDF 6 doesn't call the URI handler for the handshake (older examples
// say it does, with method GET); a visitor arriving is this callback.
static esp_err_t opened(httpd_req_t *req)
{
    int fd = httpd_req_to_sockfd(req);
    visitor_t *v = NULL;
    for (int i = 0; i < GW_WEB_SOCKETS && !v; i++)
        if (!s_visitors[i].used) v = &s_visitors[i];
    if (!v || !gw_booth_open(fd)) {
        ESP_LOGW(TAG, "NET booth: node not ready, refusing a visitor");
        return ESP_FAIL;      // closes the socket
    }
    *v = (visitor_t){.used = true, .fd = fd};
    int one = 1;              // each packet is a whole message: don't hold it back for more
    setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, &one, sizeof one);
    return ESP_OK;
}

static esp_err_t received(httpd_req_t *req)
{
    int fd = httpd_req_to_sockfd(req);
    httpd_ws_frame_t frame = {0};
    esp_err_t err = httpd_ws_recv_frame(req, &frame, 0);   // length first
    if (err != ESP_OK) return err;
    if (frame.len > PACKET_MAX) return ESP_FAIL;
    uint8_t buf[PACKET_MAX];
    frame.payload = buf;
    if (frame.len && (err = httpd_ws_recv_frame(req, &frame, frame.len)) != ESP_OK) return err;
    if (frame.type == HTTPD_WS_TYPE_BINARY && frame.len) gw_booth_packet(fd, buf, frame.len);
    return ESP_OK;
}

void gw_visitors_start(httpd_handle_t server)
{
    s_server = server;
    httpd_uri_t ws = {.uri = "/ws", .method = HTTP_GET, .handler = received, .is_websocket = true,
                      .ws_post_handshake_cb = opened};
    httpd_register_uri_handler(server, &ws);
}

void gw_visitors_stop(void) { s_server = NULL; }

void gw_visitors_keep_seats(httpd_handle_t server)
{
    for (int i = 0; i < GW_WEB_SOCKETS; i++)
        if (s_visitors[i].used && !s_visitors[i].closing)
            httpd_sess_update_lru_counter(server, s_visitors[i].fd);
}

void gw_visitors_closed(int fd)
{
    visitor_t *v = find(fd);
    if (!v) return;           // a page or status request, not a visitor
    v->used = false;
    gw_booth_close(fd);
    // The next connection may get the same number: what was theirs isn't for it
    taskENTER_CRITICAL(&s_mux);
    for (tx_t *t = s_head; t; t = t->next)
        if (t->fd == fd) t->fd = -1;
    taskEXIT_CRITICAL(&s_mux);
}

unsigned gw_visitors_count(void)
{
    unsigned n = 0;
    for (int i = 0; i < GW_WEB_SOCKETS; i++) n += s_visitors[i].used;
    return n;
}

void gw_visitors_counts(unsigned *dropped, unsigned *gone)
{
    *dropped = s_dropped;
    *gone = s_gone;
}

// visitors.h - the booth's WebSockets: who is connected, and what is waiting to go out to them.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
#pragma once
#include "esp_http_server.h"

// Connections the web server keeps open: 10 phones at most (GW_WIFI_MAX_STATIONS),
// one seat each, and some for the pages. The server needs 3 sockets more for
// itself, and the DNS and the uplink one each: CONFIG_LWIP_MAX_SOCKETS covers it.
#define GW_WEB_SOCKETS 16

void gw_visitors_start(httpd_handle_t server);        // serves /ws
void gw_visitors_stop(void);                          // nothing more is sent
void gw_visitors_keep_seats(httpd_handle_t server);   // call whenever anyone else is served
void gw_visitors_closed(int fd);                      // any socket the server closes
int gw_visitors_send(httpd_handle_t server, int fd, const char *buf, size_t len, int flags);   // for every socket
unsigned gw_visitors_count(void);                     // how many are connected now, from any task
void gw_visitors_counts(unsigned *dropped, unsigned *gone);   // packets not taken; visitors hung up on

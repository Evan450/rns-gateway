// gw_mesht.c - noticing Meshtastic: header parsing and the table of nodes heard.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
#include "gw_mesht.h"
#include <string.h>

static uint32_t le32(const uint8_t *p) { return (uint32_t)p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24; }
static void put32(uint8_t *p, uint32_t v) { p[0] = (uint8_t)v; p[1] = (uint8_t)(v >> 8); p[2] = (uint8_t)(v >> 16); p[3] = (uint8_t)(v >> 24); }

bool gw_mesht_parse(const uint8_t *b, size_t len, gw_mesht_hdr_t *h)
{
    if (len < GW_MESHT_HEADER) return false;
    h->to = le32(b);
    h->from = le32(b + 4);
    h->id = le32(b + 8);
    h->hop_limit = b[12] & 0x07;
    h->want_ack = (b[12] & 0x08) != 0;
    h->via_mqtt = (b[12] & 0x10) != 0;
    h->hop_start = (uint8_t)((b[12] & 0xE0) >> 5);
    h->channel = b[13];
    h->next_hop = b[14];
    h->relay_node = b[15];
    return true;
}

void gw_mesht_write(const gw_mesht_hdr_t *h, uint8_t out[GW_MESHT_HEADER])
{
    put32(out, h->to);
    put32(out + 4, h->from);
    put32(out + 8, h->id);
    out[12] = (uint8_t)((h->hop_limit & 0x07) | (h->want_ack ? 0x08 : 0) | (h->via_mqtt ? 0x10 : 0) |
                        ((h->hop_start << 5) & 0xE0));
    out[13] = h->channel;
    out[14] = h->next_hop;
    out[15] = h->relay_node;
}

uint8_t gw_mesht_hops(const gw_mesht_hdr_t *h)
{
    if (h->hop_start == 0 || h->hop_limit > h->hop_start) return GW_MESHT_HOPS_UNKNOWN;
    return (uint8_t)(h->hop_start - h->hop_limit);
}

void gw_mesht_init(gw_mesht_t *t) { memset(t, 0, sizeof *t); }

static bool seen_before(gw_mesht_t *t, uint32_t from, uint32_t id)
{
    for (unsigned i = 0; i < GW_MESHT_RECENT; i++)
        if (t->recent[i].from == from && t->recent[i].id == id) return true;
    t->recent[t->recent_next].from = from;
    t->recent[t->recent_next].id = id;
    t->recent_next = (t->recent_next + 1) % GW_MESHT_RECENT;
    return false;
}

void gw_mesht_frame(gw_mesht_t *t, const uint8_t *buf, size_t len, int rssi, int snr_x4, uint32_t now)
{
    gw_mesht_hdr_t h;
    if (!gw_mesht_parse(buf, len, &h)) {
        t->too_short++;
        return;
    }
    // 0 and broadcast are never a sender's own number: noise that passed the CRC
    if (h.from == 0 || h.from == 0xFFFFFFFFu) {
        t->too_short++;
        return;
    }
    t->last_ms = now;
    t->heard_any = true;
    if (seen_before(t, h.from, h.id)) t->copies++;
    else t->packets++;

    uint8_t hops = gw_mesht_hops(&h);
    gw_mesht_node_t *n = NULL;
    for (unsigned i = 0; i < t->count; i++)
        if (t->node[i].id == h.from) { n = &t->node[i]; break; }
    if (!n) {
        if (t->count < GW_MESHT_NODES) {
            n = &t->node[t->count++];
        } else {
            n = &t->node[0];   // full: forget whoever was heard longest ago
            for (unsigned i = 1; i < t->count; i++)
                if ((int32_t)(t->node[i].last_ms - n->last_ms) < 0) n = &t->node[i];
        }
        memset(n, 0, sizeof *n);
        n->id = h.from;
        n->first_ms = now;
        n->hops = GW_MESHT_HOPS_UNKNOWN;
    }
    n->last_ms = now;
    n->packets++;
    n->rssi = (int16_t)rssi;
    n->snr_x4 = (int8_t)snr_x4;
    if (hops < n->hops) n->hops = hops;   // UNKNOWN is the largest value, so any real count wins
}

unsigned gw_mesht_nodes(const gw_mesht_t *t, uint32_t now, uint32_t within, unsigned *direct)
{
    unsigned all = 0, d = 0;
    for (unsigned i = 0; i < t->count; i++) {
        if (now - t->node[i].last_ms > within) continue;
        all++;
        if (t->node[i].hops == 0) d++;
    }
    if (direct) *direct = d;
    return all;
}

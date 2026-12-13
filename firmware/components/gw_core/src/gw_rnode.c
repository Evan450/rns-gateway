// gw_rnode.c - RNode's LoRa air format: split and reassemble.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
#include "gw_rnode.h"
#include <string.h>

#define DATA (GW_RNODE_FRAME - 1)   // packet bytes per frame

int gw_rnode_split(const uint8_t *pkt, size_t len, uint8_t header,
                   uint8_t frames[2][GW_RNODE_FRAME], size_t flen[2])
{
    if (len == 0 || len > GW_RNODE_MTU) return 0;
    header &= 0xF0;
    if (len <= DATA) {
        frames[0][0] = header;
        memcpy(frames[0] + 1, pkt, len);
        flen[0] = len + 1;
        return 1;
    }
    header |= GW_RNODE_FLAG_SPLIT;
    frames[0][0] = frames[1][0] = header;
    memcpy(frames[0] + 1, pkt, DATA);
    flen[0] = GW_RNODE_FRAME;
    memcpy(frames[1] + 1, pkt + DATA, len - DATA);
    flen[1] = len - DATA + 1;
    return 2;
}

void gw_rnode_rx_init(gw_rnode_rx_t *s)
{
    s->len = 0;
    s->seq = -1;
}

static void append(gw_rnode_rx_t *s, const uint8_t *data, size_t n)
{
    if (s->len + n > sizeof s->buf) n = sizeof s->buf - s->len;   // RNode clips at its MTU too
    memcpy(s->buf + s->len, data, n);
    s->len += n;
}

size_t gw_rnode_rx(gw_rnode_rx_t *s, const uint8_t *frame, size_t n, uint8_t *out)
{
    if (n < 1) return 0;
    uint8_t header = frame[0];
    int seq = header >> 4;
    bool split = header & GW_RNODE_FLAG_SPLIT;
    frame++;
    n--;
    if (split && s->seq == seq) {          // the second half
        append(s, frame, n);
        size_t len = s->len;
        memcpy(out, s->buf, len);
        gw_rnode_rx_init(s);
        return len;
    }
    if (split) {                           // a first half: nothing pending, or a new sequence
        s->len = 0;
        s->seq = seq;
        append(s, frame, n);
        return 0;
    }
    gw_rnode_rx_init(s);                   // a whole packet: drop any half-received one
    if (n == 0) return 0;
    memcpy(out, frame, n);
    return n;
}

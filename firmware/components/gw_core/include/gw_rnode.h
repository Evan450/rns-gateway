// gw_rnode.h - RNode's LoRa air format, so the box talks to RNodes and to boxes like itself.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
//
// Python RNS reaches LoRa through RNode firmware, so an RNode's frames are the
// mesh's LoRa format. Written from RNode_Firmware's transmit() and
// receive_callback() (rnode.ino):
//
//   every frame starts with a header byte: a random sequence number in the
//   high four bits, FLAG_SPLIT in bit 0
//   a packet of up to 254 bytes goes as one frame, header + packet
//   a bigger one (up to 508) goes as two frames with the same header:
//   header + the first 254 bytes, then header + the rest
//
// Receiving follows RNode exactly, including what it does with odd input: a
// split frame while nothing is pending starts a packet; one with the pending
// sequence completes it; one with another sequence starts over; a frame that
// isn't split is a whole packet and throws away anything pending.
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define GW_RNODE_MTU 508          // RNode's MTU: the largest packet, over two frames
#define GW_RNODE_FRAME 255        // one LoRa frame, header included
#define GW_RNODE_FLAG_SPLIT 0x01

// Split pkt into frames. header is RNode's random byte (its low four bits are
// ignored). Returns the number of frames, 1 or 2, or 0 if pkt is empty or
// bigger than GW_RNODE_MTU. Unlike RNode, a 508-byte packet doesn't get a
// stray third frame holding only a header.
int gw_rnode_split(const uint8_t *pkt, size_t len, uint8_t header,
                   uint8_t frames[2][GW_RNODE_FRAME], size_t flen[2]);

typedef struct {
    uint8_t buf[GW_RNODE_MTU];
    size_t len;
    int seq;          // the pending split packet's sequence number, or -1
} gw_rnode_rx_t;

void gw_rnode_rx_init(gw_rnode_rx_t *s);
// Take one received frame. When it completes a packet, copies it to out
// (GW_RNODE_MTU bytes of room) and returns its length; otherwise 0.
size_t gw_rnode_rx(gw_rnode_rx_t *s, const uint8_t *frame, size_t n, uint8_t *out);

#ifdef __cplusplus
}
#endif

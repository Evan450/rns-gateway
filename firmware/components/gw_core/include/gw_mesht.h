// gw_mesht.h - noticing Meshtastic: its packet header, and who has been heard.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
//
// Meshtastic and Reticulum share the band but not the air format, so neither
// hears the other. The gateway doesn't join Meshtastic's mesh: now and then it
// tunes the radio to a Meshtastic channel for a short window (gw_lora.c) and
// reads the one part of each packet Meshtastic sends in the clear, the 16-byte
// routing header, so relays can forward what they can't decrypt. That says who
// sent it, how many hops it came, and whether it was relayed, which is enough
// to tell the booth's visitors that a Meshtastic mesh is around. Payloads are
// never decrypted, stored or forwarded.
//
// The header, from the Meshtastic firmware (src/mesh/RadioInterface.h,
// PacketHeader; NodeNum and PacketId are uint32_t in MeshTypes.h), sent as
// the little-endian memory of the ESP32s and nRF52s that run it:
//   0  to          uint32  destination node, 0xFFFFFFFF for broadcast
//   4  from        uint32  the node that made the packet (relays don't change it)
//   8  id          uint32  the sender's packet number
//   12 flags       uint8   hop_limit 0x07, want_ack 0x08, via_mqtt 0x10, hop_start 0xE0 (>> 5)
//   13 channel     uint8   a hash of the channel's name and key
//   14 next_hop    uint8   last byte of the node meant to relay it next, or 0
//   15 relay_node  uint8   last byte of the node that last sent it, or 0
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define GW_MESHT_HEADER 16
#define GW_MESHT_NODES 32          // nodes remembered; the least recently heard goes first
#define GW_MESHT_RECENT 16         // packets remembered, to tell a relayed copy from a new one
#define GW_MESHT_HOPS_UNKNOWN 0xFF // senders older than Meshtastic 2.3 don't fill in hop_start

typedef struct {
    uint32_t to, from, id;
    uint8_t hop_limit, hop_start;
    bool want_ack, via_mqtt;
    uint8_t channel, next_hop, relay_node;
} gw_mesht_hdr_t;

typedef struct {
    uint32_t id;
    uint32_t first_ms, last_ms;
    uint32_t packets;
    int16_t rssi;              // dBm, of the last packet from it
    int8_t snr_x4;
    uint8_t hops;              // fewest hops it has been heard over; 0 = in range of the box
} gw_mesht_node_t;

typedef struct {
    gw_mesht_node_t node[GW_MESHT_NODES];
    unsigned count;
    uint32_t packets;          // distinct packets heard
    uint32_t copies;           // the same packet again, relayed by another node
    uint32_t crc_errors;       // frames on the Meshtastic channel that arrived damaged
    uint32_t too_short;        // frames shorter than a header: not Meshtastic's
    uint32_t windows, listened_ms;
    uint32_t last_ms;          // when anything was last heard
    bool heard_any;
    struct { uint32_t from, id; } recent[GW_MESHT_RECENT];
    unsigned recent_next;
} gw_mesht_t;

// Read a received frame's header. False if it's too short to be one.
bool gw_mesht_parse(const uint8_t *buf, size_t len, gw_mesht_hdr_t *h);
// Hops a packet has come: hop_start - hop_limit, or GW_MESHT_HOPS_UNKNOWN.
uint8_t gw_mesht_hops(const gw_mesht_hdr_t *h);
// Build a header (the host tests' and the emulator's Meshtastic stand-ins use it).
void gw_mesht_write(const gw_mesht_hdr_t *h, uint8_t out[GW_MESHT_HEADER]);

void gw_mesht_init(gw_mesht_t *t);
// Account for one frame heard on the Meshtastic channel.
void gw_mesht_frame(gw_mesht_t *t, const uint8_t *buf, size_t len, int rssi, int snr_x4, uint32_t now_ms);
// Nodes heard in the last within_ms; direct counts only those heard with 0 hops.
unsigned gw_mesht_nodes(const gw_mesht_t *t, uint32_t now_ms, uint32_t within_ms, unsigned *direct);

#ifdef __cplusplus
}
#endif

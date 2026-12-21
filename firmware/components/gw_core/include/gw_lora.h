// gw_lora.h - the LoRa modem: an SX1262 driven the way RNode drives one.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
//
// Hand-written from Semtech's SX1261/2 datasheet (DS_SX1261-2 v2.1) and checked
// against RNode_Firmware's sx126x.cpp, which is what every RNode on the mesh
// runs, so the two must agree on the air: private sync word 0x1424, explicit
// header, CRC on, standard IQ, RNode's preamble length, and the datasheet's
// errata fixes RNode applies (IQ register 0x0736, 500 kHz register 0x0889, TX
// clamp 0x08D8).
//
// gw_lora_poll() runs the whole thing from one task: no interrupts, no locks.
// It sends queued packets as RNode frames, listening first and backing off
// the way RNode's CSMA does, and hands back packets as they arrive.
//
// It can also visit a second channel now and then, only to listen: a
// Meshtastic preset's, so the box can tell whether a Meshtastic mesh is around
// (gw_mesht.h). While it's there it is deaf to Reticulum and sends nothing;
// what Reticulum queues meanwhile waits, up to GW_LORA_QUEUE packets.
//
// Plain C over gw_radio_bus_t, so the host tests drive it against the same
// SX1262 model the emulator uses (sim/devices.py).
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "gw_bus.h"
#include "gw_mesht.h"
#include "gw_rnode.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
    uint32_t freq_hz;
    uint32_t bw_hz;        // 7800 ... 500000; rounded up to the chip's next bandwidth
    uint8_t sf;            // 5 ... 12
    uint8_t cr;            // coding rate denominator, 5 ... 8 (4/5 ... 4/8), as RNS writes it
    int8_t tx_dbm;         // the chip's own output, -9 ... 22; any external PA adds to it
    bool tcxo;             // DIO3 powers a 1.8 V TCXO (the Heltec V4 has one)
    bool dio2_rf_switch;   // DIO2 drives the antenna switch
} gw_lora_cfg_t;

#define GW_LORA_QUEUE 4

// The listen-only visit. Meshtastic's air format, from its firmware: sync word
// 0x2B (RadioLibInterface.h; RadioLib writes it to the SX126x as 0x24 0xB4),
// a 16-symbol preamble below 1 GHz (RadioInterface.h), explicit header, CRC on.
// Its US default, LongFast, is 250 kHz, SF11, 4/5 (MeshRadio.h) in slot 20 of
// 104: 906.875 MHz.
typedef struct {
    uint32_t freq_hz, bw_hz;
    uint8_t sf, cr;
    uint32_t window_ms;    // how long each visit lasts; 0 never visits
    uint32_t every_ms;     // from the end of one visit to the start of the next
} gw_lora_peek_t;
#define GW_MESHT_SYNC_MSB 0x24
#define GW_MESHT_SYNC_LSB 0xB4
#define GW_MESHT_PREAMBLE 16

typedef struct {
    uint32_t tx_packets, tx_frames, rx_frames, rx_packets;
    uint32_t rx_crc_errors, tx_dropped, tx_timeouts, chip_errors;
    int last_rssi;         // dBm, of the last frame received
    int last_snr_x4;       // dB x 4
} gw_lora_stats_t;

typedef struct {
    const gw_radio_bus_t *bus;
    gw_lora_cfg_t cfg;
    // derived, as RNode derives them (updateBitrate)
    uint32_t bitrate;      // bits/s
    uint16_t preamble;     // symbols
    uint32_t slot_ms, difs_ms;
    float symbol_ms;

    enum { GW_LORA_OFF, GW_LORA_RX, GW_LORA_TX } state;
    uint8_t q[GW_LORA_QUEUE][GW_RNODE_MTU];
    uint16_t qlen[GW_LORA_QUEUE];
    unsigned qhead, qcount;
    uint8_t frames[2][GW_RNODE_FRAME];
    size_t flen[2];
    int nframes, cur;
    uint32_t tx_started, tx_limit_ms;
    bool busy_air;         // a frame is coming in: don't talk over it
    uint32_t air_seen, hold_until;
    gw_rnode_rx_t rx;
    uint32_t rand;
    gw_lora_stats_t stats;
    gw_lora_peek_t peek;
    gw_mesht_t *mt;        // where what's heard on a visit goes; NULL never visits
    bool peeking;
    uint32_t peek_at, peek_end;
} gw_lora_t;

// Derived figures, also used by the node (bitrate) and the tests.
uint32_t gw_lora_bitrate(const gw_lora_cfg_t *c);
uint16_t gw_lora_preamble(const gw_lora_cfg_t *c);
uint32_t gw_lora_airtime_ms(const gw_lora_cfg_t *c, uint16_t preamble, size_t len);

// Reset and set up the chip, then listen. seed feeds RNode's random header
// byte and the backoff. GW_OK, or an error if the chip doesn't answer as an
// SX1262 should (the radio then stays off).
int gw_lora_start(gw_lora_t *m, const gw_radio_bus_t *bus, const gw_lora_cfg_t *cfg, uint32_t seed, uint32_t now_ms);
void gw_lora_stop(gw_lora_t *m);   // radio to sleep, front end off
// The same for a radio nothing has started, whatever state a reset left it in.
int gw_lora_park(const gw_radio_bus_t *bus);
// Visit p's channel every so often (after gw_lora_start), recording what's
// heard in mt. The first visit starts within a minute, so a fresh box soon
// has something to show.
void gw_lora_peek(gw_lora_t *m, const gw_lora_peek_t *p, gw_mesht_t *mt, uint32_t now_ms);
// Queue one packet. False if it's too big or the queue is full (then counted
// in tx_dropped): Reticulum copes with loss, a stalled node loop it doesn't.
bool gw_lora_send(gw_lora_t *m, const uint8_t *pkt, size_t len);
// Do whatever is due. Returns a received packet's length (copied to out,
// GW_RNODE_MTU bytes of room) or 0.
size_t gw_lora_poll(gw_lora_t *m, uint32_t now_ms, uint8_t *out);

#ifdef __cplusplus
}
#endif

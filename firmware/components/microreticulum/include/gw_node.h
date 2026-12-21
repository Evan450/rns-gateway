// gw_node.h - the Reticulum transport node: the booth's visitors, the uplink, the rest of the mesh.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
//
// One task owns the whole Reticulum stack, which isn't thread-safe. The web
// server's task only queues work for it (gw_booth_*), and the node hands
// packets back to the web server through cfg.booth_send.
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "gw_lora.h"

#ifdef __cplusplus
extern "C" {
#endif

// Sends one Reticulum packet to one booth visitor as a WebSocket message.
// Called from the node's task; must not block for long.
typedef bool (*gw_booth_send_fn)(int client, const uint8_t *data, size_t len);

typedef struct {
    const uint8_t *identity_key;   // the transport identity: 64 bytes, as Python RNS stores one
    const char *identity_note;     // for the log: "new", "stored" or "temporary"
    gw_booth_send_fn booth_send;
    void (*activity)(void);        // someone used the box (lights, WiFi optimizer); may be NULL
    const char *uplink_host;       // a Reticulum TCP server to join, or NULL/"" for none
    int uplink_port;
    const gw_radio_bus_t *radio;   // the LoRa radio, or NULL for none
    gw_lora_cfg_t lora;            // its settings; freq_hz 0 leaves the radio off
    uint32_t lora_seed;            // for RNode's random frame header and the backoff
    gw_lora_peek_t mesht;          // visits to a Meshtastic channel; window_ms 0 never visits
} gw_node_config_t;

typedef struct {
    bool running;
    bool uplink_online;
    unsigned booth_clients;
    unsigned announces_heard;      // distinct destinations in the replay list
    unsigned replays;              // announces replayed to new visitors, in total
    char identity[33];             // transport identity hash, hex
    bool lora_on;                  // the radio started and is listening
    gw_lora_stats_t lora;
    // Meshtastic, as heard on the visits (gw_mesht.h)
    bool mesht_on;                 // visits are scheduled
    uint32_t mesht_windows, mesht_listened_ms;
    uint32_t mesht_packets, mesht_copies, mesht_crc_errors;
    unsigned mesht_remembered;     // nodes in the table, up to GW_MESHT_NODES
    unsigned mesht_hour, mesht_hour_direct;   // nodes heard in the last hour; of them, with 0 hops
    bool mesht_heard_any;
    uint32_t mesht_last_ms;        // when anything was last heard, on esp_timer's clock
    int mesht_best_rssi;           // the strongest node heard in the last hour, dBm
} gw_node_stats_t;

// Runs the node; never returns. Call from a task with at least 16 KB of stack.
void gw_node_run(const gw_node_config_t *cfg);

// Safe from any task. client is any int unique among open connections (the
// web server uses the socket number). Each returns false if the node's queue
// is full or the node isn't running; the packet is then dropped, as a radio
// would drop it.
bool gw_booth_open(int client);
bool gw_booth_packet(int client, const uint8_t *data, size_t len);
void gw_booth_close(int client);

void gw_node_stats(gw_node_stats_t *out);

#ifdef __cplusplus
}
#endif

// gw_app.h - what main.c and net.c share.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
#pragma once
#include <stddef.h>
#include <stdint.h>
#include "gw_battery.h"
#include "gw_ina228.h"
#include "gw_power.h"

#define GW_FAULT_HOLD_LOST (1u << 0)   // the power controller reset itself at least once
#define GW_FAULT_CHARGER   (1u << 1)   // both charger status lines low: a wiring fault

typedef struct {
    uint32_t boots, uptime_ms, requests, button_presses, faults;
    const char *last_poweroff;
    gw_power_state_t power_state;
    bool have_ina;
    gw_ina228_reading_t ina;
    gw_charge_t charge;
} gw_status_t;

uint32_t gw_now_ms(void);
void gw_status_get(gw_status_t *out);
void gw_activity(void);   // flash the Activity light: someone used the gateway

#define GW_IDENT_KEY 64   // bytes: an X25519 private key, then an Ed25519 seed
typedef enum { GW_IDENT_TEMPORARY = 0, GW_IDENT_NEW, GW_IDENT_STORED } gw_ident_t;
// The box's identity, made on the first boot. Call before the radio or WiFi starts.
gw_ident_t gw_ident_load(uint8_t key[GW_IDENT_KEY]);

void gw_net_start(void);
void gw_net_stop(void);
void gw_net_use(void);       // someone is using the booth: a page, or a phone joining the WiFi
bool gw_net_used(void);      // has anyone since the last call, or is a visitor connected now?
void gw_net_wifi(bool up);   // switch the access point off, or back on

// The relay profile (wifi.c): WiFi off when nobody uses the booth.
void gw_wifi_manage(uint32_t hold_ms, float miss_j);   // start it; without this WiFi stays up
void gw_wifi_press(void);    // the booth button
void gw_wifi_save(void);     // keep what it has learned: before the power goes
bool gw_wifi_managed(unsigned *offs);   // is it running, and how often has it switched WiFi off
typedef struct {
    bool card_in, powered, mounted;
    int error;                 // esp_err_t of the last failed mount, 0 if none
    uint32_t size_mb, free_mb;
    char name[8];              // the card's product name, from its CID
    int khz;                   // the bus clock it runs at
} gw_sd_status_t;
void gw_sd_start(void);
void gw_sd_stop(void);         // unmount and power the card off; never mounts again
void gw_sd_status(gw_sd_status_t *out);

int gw_net_stations(void);   // phones on the booth's WiFi now; -1 in the emulator
gw_power_t *gw_carrier_io(void);   // the carrier's expander: card power and detect, charger
bool gw_net_booth_send(int client, const uint8_t *data, size_t len);   // for the node: one packet to one visitor

// gw_lights.h - the four lights and the booth button on the indicator board (TCA9534 at 0x20).
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
//
// P0-P3 sink the LEDs (cathode to the pin): a pin driven low lights its LED.
// The TCA9534 powers up with every pin an input, so an unconfigured board is
// dark. P4 reads the button: 10k pull-up, pressed = low. The board has no
// interrupt line to the Heltec, so the button is polled.
#pragma once
#include "gw_bus.h"

#define GW_LIGHTS_ADDR 0x20
#define GW_LIGHTS_BTN  (1u << 4)

enum { GW_LIGHT_POWER, GW_LIGHT_ACTIVITY, GW_LIGHT_BATTERY, GW_LIGHT_FAULT, GW_LIGHT_COUNT };

typedef enum {
    GW_LIGHT_OFF = 0,
    GW_LIGHT_ON,
    GW_LIGHT_SLOW,   // 1 Hz: battery low
    GW_LIGHT_FAST,   // 4 Hz: shutting down
} gw_light_mode_t;

#define GW_LIGHT_SLOW_MS 1000
#define GW_LIGHT_FAST_MS 250

typedef struct {
    const gw_i2c_t *bus;
    gw_light_mode_t mode[GW_LIGHT_COUNT];
    uint32_t flash_until[GW_LIGHT_COUNT];
    int written;   // last value written to the output register, -1 = none yet
    bool ready;
} gw_lights_t;

typedef struct {
    uint8_t count;     // consecutive readings that disagree with `pressed`
    bool pressed;      // debounced state
    uint32_t presses;  // presses seen since start
} gw_button_t;

void gw_lights_init(gw_lights_t *l, const gw_i2c_t *bus);
int gw_lights_start(gw_lights_t *l);
void gw_lights_set(gw_lights_t *l, int which, gw_light_mode_t mode);
// Light `which` for `ms` from `now`, over whatever its mode is (Activity's blips).
void gw_lights_flash(gw_lights_t *l, int which, uint32_t now_ms, uint32_t ms);
uint8_t gw_lights_lit(const gw_lights_t *l, uint32_t now_ms);   // bit n = light n is on
// Write the output register if what should be lit changed. Retries start() if
// the board wasn't there before.
int gw_lights_update(gw_lights_t *l, uint32_t now_ms);
int gw_lights_read_button(gw_lights_t *l, bool *pressed);

// Two equal readings in a row change the state (50 ms at 25 ms polls).
// Returns true once per press, on the way down.
bool gw_button_feed(gw_button_t *b, bool raw_pressed);

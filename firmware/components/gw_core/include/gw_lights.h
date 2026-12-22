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

// A steady light costs 8.7 mA, a tenth of what the box runs on with its WiFi
// off, so whatever can last for days is a short blink. ON is for what lasts
// minutes or comes with sunshine.
typedef enum {
    GW_LIGHT_OFF = 0,
    GW_LIGHT_ON,     // charging; and Power for a while after start or a button press
    GW_LIGHT_SLOW,   // once a second: battery low, fault
    GW_LIGHT_FAST,   // 4 Hz: shutting down
    GW_LIGHT_BLIP,   // a blip every 4 s: running
} gw_light_mode_t;

#define GW_LIGHT_SLOW_MS 1000
#define GW_LIGHT_SLOW_ON_MS 100
#define GW_LIGHT_FAST_MS 250
#define GW_LIGHT_BLIP_MS 4000
#define GW_LIGHT_BLIP_ON_MS 40
#define GW_LIGHT_GREET_MS 10000   // how long Power holds steady when someone's there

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
// How long from now until what's lit may change, at most max_ms.
uint32_t gw_lights_next_ms(const gw_lights_t *l, uint32_t now_ms, uint32_t max_ms);
// Write the output register if it doesn't show `lit` yet. Retries start() if
// the board wasn't there before. Only this and gw_lights_read_button() use the
// bus, so a caller can work out `lit` under a lock and do this outside it.
int gw_lights_show(gw_lights_t *l, uint8_t lit);
int gw_lights_update(gw_lights_t *l, uint32_t now_ms);   // both in one
int gw_lights_read_button(gw_lights_t *l, bool *pressed);

// Two equal readings in a row change the state (50 ms at 25 ms polls).
// Returns true once per press, on the way down.
bool gw_button_feed(gw_button_t *b, bool raw_pressed);

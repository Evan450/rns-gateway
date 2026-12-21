// gw_battery.h - what the charger's status pins mean, and what the Battery light shows.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
//
// BQ24650 STAT1/STAT2 are open drain with pull-ups (datasheet SLUSA75B, pin
// table): STAT1 low = charging, STAT2 low = charge complete, both high = not
// charging (no sun, sleep) or any fault, which includes the battery being
// outside its temperature window. The pins can't tell those apart.
#pragma once
#include <stdbool.h>
#include "gw_lights.h"

#define GW_BATTERY_LOW_V 3.40f   // under load; slow-blink the Battery light below this.
                                 // At 3.20 V the box stops: gw_lowbatt.h

typedef enum {
    GW_CHG_IDLE = 0,    // both high: night, no panel, or a fault (cold/hot lockout included)
    GW_CHG_CHARGING,    // STAT1 low
    GW_CHG_DONE,        // STAT2 low
    GW_CHG_INVALID,     // both low: the datasheet never does this, so a wiring fault
} gw_charge_t;

gw_charge_t gw_charge_decode(bool stat1_high, bool stat2_high);
const char *gw_charge_name(gw_charge_t c);

// Charging: on. Battery low: slow blink. Otherwise off. Without a voltage
// reading (no INA228), only the charging state can show.
gw_light_mode_t gw_battery_light(gw_charge_t c, bool have_vbat, float vbat_v);

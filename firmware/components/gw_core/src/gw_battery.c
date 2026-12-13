// gw_battery.c - charger status and the Battery light.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
#include "gw_battery.h"

gw_charge_t gw_charge_decode(bool stat1_high, bool stat2_high)
{
    if (!stat1_high && !stat2_high) return GW_CHG_INVALID;
    if (!stat1_high) return GW_CHG_CHARGING;
    if (!stat2_high) return GW_CHG_DONE;
    return GW_CHG_IDLE;
}

const char *gw_charge_name(gw_charge_t c)
{
    switch (c) {
    case GW_CHG_IDLE:     return "idle";
    case GW_CHG_CHARGING: return "charging";
    case GW_CHG_DONE:     return "done";
    case GW_CHG_INVALID:  return "invalid";
    }
    return "?";
}

gw_light_mode_t gw_battery_light(gw_charge_t c, bool have_vbat, float vbat_v)
{
    if (c == GW_CHG_CHARGING) return GW_LIGHT_ON;
    if (have_vbat && vbat_v < GW_BATTERY_LOW_V) return GW_LIGHT_SLOW;
    return GW_LIGHT_OFF;
}

// gw_lowbatt.c - stop before the cell is too flat for the sun to bring it back.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
#include "gw_lowbatt.h"

// Without a believable reading of a cell the box is draining, there is nothing
// to protect: no carrier, or USB is doing the work.
static bool draining(bool have, float vbat_v, float current_a)
{
    return have && vbat_v >= GW_LOWBATT_MIN_V && current_a >= GW_LOWBATT_LOAD_A;
}

bool gw_lowbatt_feed(gw_lowbatt_t *g, bool have, float vbat_v, float current_a)
{
    if (!draining(have, vbat_v, current_a) || vbat_v >= GW_LOWBATT_STOP_V) {
        g->low_reads = 0;
        return false;
    }
    if (g->low_reads < GW_LOWBATT_READS) g->low_reads++;
    return g->low_reads >= GW_LOWBATT_READS;
}

bool gw_lowbatt_may_start(bool have, float vbat_v, float current_a, bool was_flat)
{
    if (!draining(have, vbat_v, current_a)) return true;
    return vbat_v >= (was_flat ? GW_LOWBATT_START_V : GW_LOWBATT_STOP_V);
}

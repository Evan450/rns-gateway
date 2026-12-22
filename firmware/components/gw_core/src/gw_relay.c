// gw_relay.c - when the booth's WiFi is up in the relay profile.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
#include "gw_relay.h"
#include <string.h>

// A quiet spell is measured with a 32-bit millisecond clock, which wraps after
// 49 days. Past this long it stops growing.
#define QUIET_MAX_MS 0x7FFFFFFFu   // 24 days

void gw_relay_init(gw_relay_t *r, const gw_opt_costs_t *costs, uint32_t hold_ms, uint32_t now_ms)
{
    memset(r, 0, sizeof *r);
    gw_opt_init(&r->opt, costs);
    r->hold_ms = hold_ms;
    r->last = r->woke = now_ms;
    r->held = r->on = true;
}

bool gw_relay_feed(gw_relay_t *r, uint32_t now, bool in_use, bool press, int hour, bool battery_low)
{
    if (r->quiet && now - r->last > QUIET_MAX_MS) r->last = now - QUIET_MAX_MS;

    if (in_use || press) {
        // The spell is over, and its length says what each timeout would have cost.
        // One shorter than every timeout is only a pause while a page loads.
        if (r->quiet && now - r->last >= gw_opt_arms_ms[0]) {
            gw_opt_observe(&r->opt, r->ctx, &r->choice, now - r->last);
            r->learned = true;
        }
        r->quiet = false;
        r->last = now;
        r->on = true;
    }
    if (press) {
        r->woke = now;
        r->held = true;
    }
    if (r->held && now - r->woke >= r->hold_ms) r->held = false;
    if (in_use || r->held) return true;

    if (!r->quiet) {      // a spell starts at the last use, not when the hold ran out
        r->quiet = true;
        r->ctx = gw_opt_context(hour, battery_low);
        r->choice = gw_opt_choose(&r->opt, r->ctx);
    }
    if (r->choice.timeout_ms != GW_OPT_NEVER && now - r->last >= r->choice.timeout_ms) r->on = false;
    return r->on;
}

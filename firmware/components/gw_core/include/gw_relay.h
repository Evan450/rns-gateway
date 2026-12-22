// gw_relay.h - when the booth's WiFi is up in the relay profile.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
//
// Up while anyone uses it, and for a while after: gw_optim picks how long.
// The button brings it back, and then it waits long enough for the person who
// pressed it to find the network and open the page.
#pragma once
#include "gw_optim.h"

typedef struct {
    gw_opt_t opt;
    gw_opt_choice_t choice;   // the timeout for the quiet spell running now
    int ctx;
    uint32_t hold_ms;         // how long a press keeps it up with nobody on it
    uint32_t last, woke;      // the last use or press; the last press
    bool held, quiet, on;
    bool learned;             // opt changed since this was last cleared: worth saving
} gw_relay_t;

// WiFi counts as up, as if the button had just been pressed: someone switched
// the box on. Load any saved state into opt after this.
void gw_relay_init(gw_relay_t *r, const gw_opt_costs_t *costs, uint32_t hold_ms, uint32_t now_ms);

// Call every second or so, and at once on a press. in_use: someone is on the
// booth, or has been since the last call. hour: 0-23, or -1 if the clock isn't
// set. Returns whether WiFi should be up.
bool gw_relay_feed(gw_relay_t *r, uint32_t now_ms, bool in_use, bool press, int hour, bool battery_low);

// gw_optim.h - learns how long to keep WiFi up after the last activity, per situation.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
//
// The problem is the classic power-management timeout: after the last booth
// visitor or client goes quiet, keep the access point up for T seconds, then
// switch it off. Too short and the next visitor finds it off, has to press the
// button and wait (and the restart costs energy); too long and the radio
// burns power for nobody.
//
// The method is the "experts" approach to dynamic power management (Dhiman &
// Rosing, ICCAD 2006): a fixed set of candidate timeouts are the experts and
// an online learner picks among them. The weights are Hedge (Freund & Schapire,
// 1997) with Fixed Share (Herbster & Warmuth, 1998), so they keep tracking when
// the best timeout drifts with the seasons or the site; it acts on the
// highest-weight timeout. One learner per
// context: time-of-day block (if the clock is known) x battery band.
//
// It learns from every candidate at once, not only the one it used: once the
// next activity arrives, the length of the idle gap tells exactly what each
// timeout would have cost on it. So learning is fast, and the comparison with
// the preset is exact, which is what the fallback below relies on.
//
// Falls back to the preset (break-even) timeout when a context has too little data, when
// the learner has recently been doing worse than the preset would have on the
// same gaps, or when the stored state is damaged. It keeps learning in the
// background either way, so it can take over again once it earns it.
#pragma once
#include <stdbool.h>
#include <stdint.h>

#define GW_OPT_ARMS        8
#define GW_OPT_BLOCKS      7      // six 4-hour blocks, plus "clock unknown"
#define GW_OPT_BANDS       2      // battery ok, battery low
#define GW_OPT_CTX         (GW_OPT_BLOCKS * GW_OPT_BANDS)
#define GW_OPT_NEVER       UINT32_MAX   // the "keep it on" arm: what gateway mode does
#define GW_OPT_VERSION     2

// The candidate timeouts, in ms.
extern const uint32_t gw_opt_arms_ms[GW_OPT_ARMS];

typedef struct {
    float on_extra_w;   // what the access point costs over WiFi off (watts)
    float wake_j;       // energy to bring WiFi back up
    float miss_j;       // what a visitor finding it off is "worth", in joules: the knob
    float low_batt_x;   // energy counts this many times more in the low-battery band
} gw_opt_costs_t;

typedef struct {
    uint32_t magic, version;
    float w[GW_OPT_CTX][GW_OPT_ARMS];   // normalised weights per context
    uint32_t n[GW_OPT_CTX];             // gaps seen per context
    float cost_learner[GW_OPT_CTX];     // discounted cost of the learner's picks
    float cost_preset[GW_OPT_CTX];      // ... and of the preset, on the same gaps
    uint32_t crc;                       // over everything above; must stay last
} gw_opt_state_t;

typedef struct {
    gw_opt_state_t s;
    gw_opt_costs_t costs;
    float eta;          // learning rate
    float share;        // Fixed Share mixing
    float decay;        // per-gap discount on the running cost comparison
    float margin;       // learner in charge while its cost <= preset's x (1 + margin); negative = must be better
    uint32_t min_gaps;  // gaps a context needs before the learner is trusted
    // The fallback, per battery band. gw_opt_init sets it to the arm nearest
    // the break-even ("ski rental") timeout for the costs, T = (wake + miss) /
    // on-power, the textbook choice when the costs are known and the traffic
    // isn't. An app can overwrite it (gateway mode: the "never" arm).
    uint8_t preset_arm[GW_OPT_BANDS];
} gw_opt_t;

typedef struct {
    uint32_t timeout_ms;   // what to use
    uint8_t arm;           // the arm that timeout came from
    uint8_t learner_arm;   // the learner's pick, its highest-weight arm (tracked even when the preset is used)
    bool preset;           // true = fell back to the preset
} gw_opt_choice_t;

void gw_opt_init(gw_opt_t *o, const gw_opt_costs_t *costs);

// Restore saved state. Returns false (and starts fresh) if it is damaged, from
// another version, or holds impossible numbers.
bool gw_opt_load(gw_opt_t *o, const gw_opt_state_t *saved);
// Fills in the CRC; save the result as one blob.
void gw_opt_save(gw_opt_t *o, gw_opt_state_t *out);

// hour: 0-23, or -1 if the clock isn't set. battery_low: the low band.
int gw_opt_context(int hour, bool battery_low);

// Pick the timeout to use for the idle gap starting now.
gw_opt_choice_t gw_opt_choose(gw_opt_t *o, int ctx);

// The gap ended: activity came gap_ms after the last one. `c` is what choose()
// returned for this gap. Updates every arm's weight from its counterfactual cost.
void gw_opt_observe(gw_opt_t *o, int ctx, const gw_opt_choice_t *c, uint32_t gap_ms);

// What timeout `timeout_ms` costs on a gap of gap_ms (joules, weighted).
float gw_opt_cost(const gw_opt_costs_t *k, uint32_t timeout_ms, uint32_t gap_ms, bool battery_low);

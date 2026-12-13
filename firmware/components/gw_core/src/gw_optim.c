// gw_optim.c - Hedge + Fixed Share over candidate WiFi timeouts, with a preset fallback.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
#include "gw_optim.h"
#include <math.h>
#include <stddef.h>
#include <string.h>

#define MAGIC 0x6F707447u   // "Gtpo"

const uint32_t gw_opt_arms_ms[GW_OPT_ARMS] = {
    10000, 30000, 60000, 120000, 180000, 300000, 900000, GW_OPT_NEVER,
};

static uint32_t crc32(const void *data, size_t n)
{
    const uint8_t *p = data;
    uint32_t c = 0xFFFFFFFFu;
    while (n--) {
        c ^= *p++;
        for (int k = 0; k < 8; k++) c = (c >> 1) ^ (0xEDB88320u & (0u - (c & 1u)));
    }
    return ~c;
}

static void fresh(gw_opt_t *o)
{
    memset(&o->s, 0, sizeof o->s);
    o->s.magic = MAGIC;
    o->s.version = GW_OPT_VERSION;
    for (int c = 0; c < GW_OPT_CTX; c++)
        for (int a = 0; a < GW_OPT_ARMS; a++) o->s.w[c][a] = 1.0f / GW_OPT_ARMS;
}

void gw_opt_init(gw_opt_t *o, const gw_opt_costs_t *costs)
{
    o->costs = *costs;
    // Tuned by sim/optim_eval.py --tune on training traces (seeds 101-103),
    // never on the traces the report is scored on.
    o->eta = 0.2f;
    o->share = 0.002f;
    o->decay = 0.99f;     // the comparison looks back over roughly the last 100 gaps
    o->margin = -0.02f;   // the learner must be 2% better than the preset to take over
    o->min_gaps = 10;
    for (int band = 0; band < GW_OPT_BANDS; band++) {
        float x = band ? costs->low_batt_x : 1.0f;
        float t = costs->on_extra_w > 0 ? (x * costs->wake_j + costs->miss_j) / (x * costs->on_extra_w)
                                        : 1e9f;   // seconds
        int best = 0;
        float bestd = 1e30f;
        for (int a = 0; a < GW_OPT_ARMS - 1; a++) {   // never "never" unless the app says so
            float d = fabsf(logf((float)gw_opt_arms_ms[a] / 1000.0f) - logf(t));
            if (d < bestd) { bestd = d; best = a; }
        }
        o->preset_arm[band] = (uint8_t)best;
    }
    fresh(o);
}

static bool sane(const gw_opt_state_t *s)
{
    if (s->magic != MAGIC || s->version != GW_OPT_VERSION) return false;
    for (int c = 0; c < GW_OPT_CTX; c++) {
        float sum = 0;
        for (int a = 0; a < GW_OPT_ARMS; a++) {
            float w = s->w[c][a];
            if (!(w >= 0.0f && w <= 1.0f)) return false;   // also catches NaN
            sum += w;
        }
        if (fabsf(sum - 1.0f) > 1e-3f) return false;
        if (!(s->cost_learner[c] >= 0.0f) || !(s->cost_preset[c] >= 0.0f)) return false;
        if (!isfinite(s->cost_learner[c]) || !isfinite(s->cost_preset[c])) return false;
    }
    return true;
}

bool gw_opt_load(gw_opt_t *o, const gw_opt_state_t *saved)
{
    if (crc32(saved, offsetof(gw_opt_state_t, crc)) != saved->crc || !sane(saved)) {
        fresh(o);
        return false;
    }
    o->s = *saved;
    return true;
}

void gw_opt_save(gw_opt_t *o, gw_opt_state_t *out)
{
    o->s.crc = crc32(&o->s, offsetof(gw_opt_state_t, crc));
    *out = o->s;
}

int gw_opt_context(int hour, bool battery_low)
{
    int block = (hour >= 0 && hour < 24) ? hour / 4 : GW_OPT_BLOCKS - 1;
    return block * GW_OPT_BANDS + (battery_low ? 1 : 0);
}

static bool ctx_low(int ctx) { return (ctx % GW_OPT_BANDS) == 1; }

float gw_opt_cost(const gw_opt_costs_t *k, uint32_t timeout_ms, uint32_t gap_ms, bool battery_low)
{
    float x = battery_low ? k->low_batt_x : 1.0f;
    float on_s = (float)(gap_ms < timeout_ms ? gap_ms : timeout_ms) / 1000.0f;
    float cost = x * k->on_extra_w * on_s;
    if (gap_ms > timeout_ms) cost += x * k->wake_j + k->miss_j;
    return cost;
}

gw_opt_choice_t gw_opt_choose(gw_opt_t *o, int ctx)
{
    gw_opt_choice_t c = {0};
    if (ctx < 0 || ctx >= GW_OPT_CTX) ctx = GW_OPT_CTX - 1;
    // Act on the highest-weight arm; ties go to the shorter timeout, which
    // spends less. Sampling in proportion to the weights (Hedge's textbook
    // choice) was measured worse: Fixed Share keeps a sliver of weight on every
    // arm, and when that arm is "10 s" the sliver carries a missed visitor's
    // cost, which left the learner ~6% behind a preset it actually agreed with.
    const float *w = o->s.w[ctx];
    for (int a = 1; a < GW_OPT_ARMS; a++)
        if (w[a] > w[c.learner_arm]) c.learner_arm = (uint8_t)a;
    bool trusted = o->s.n[ctx] >= o->min_gaps &&
                   o->s.cost_learner[ctx] <= o->s.cost_preset[ctx] * (1.0f + o->margin);
    c.preset = !trusted;
    c.arm = trusted ? c.learner_arm : o->preset_arm[ctx % GW_OPT_BANDS];
    c.timeout_ms = gw_opt_arms_ms[c.arm];
    return c;
}

void gw_opt_observe(gw_opt_t *o, int ctx, const gw_opt_choice_t *c, uint32_t gap_ms)
{
    if (ctx < 0 || ctx >= GW_OPT_CTX) ctx = GW_OPT_CTX - 1;
    bool low = ctx_low(ctx);
    float cost[GW_OPT_ARMS];
    for (int a = 0; a < GW_OPT_ARMS; a++)
        cost[a] = gw_opt_cost(&o->costs, gw_opt_arms_ms[a], gap_ms, low);
    // Hedge wants losses in [0, 1]. Loss 1 = as bad as the preset missing a
    // visitor; anything worse is capped there. Scaling by each gap's worst arm
    // instead let "never off" (hours of radio) squash every other difference
    // to a few percent, and the learner took hundreds of gaps to move.
    int pa = o->preset_arm[ctx % GW_OPT_BANDS];
    float scale = gw_opt_cost(&o->costs, gw_opt_arms_ms[pa < GW_OPT_ARMS - 1 ? pa : 4], GW_OPT_NEVER - 1, low);
    float sum = 0, *w = o->s.w[ctx];
    for (int a = 0; a < GW_OPT_ARMS; a++) {
        float loss = scale > 0 ? cost[a] / scale : 0;
        if (loss > 1.0f) loss = 1.0f;
        w[a] *= expf(-o->eta * loss);
        sum += w[a];
    }
    for (int a = 0; a < GW_OPT_ARMS; a++) {
        float v = sum > 0 ? w[a] / sum : 1.0f / GW_OPT_ARMS;
        w[a] = (1.0f - o->share) * v + o->share / GW_OPT_ARMS;   // Fixed Share
    }
    // The learner is judged on the arm it would have used, even while the
    // preset is in charge, so it can earn control back.
    int la = c->learner_arm < GW_OPT_ARMS ? c->learner_arm : pa;
    o->s.cost_learner[ctx] = o->decay * o->s.cost_learner[ctx] + cost[la];
    o->s.cost_preset[ctx] = o->decay * o->s.cost_preset[ctx] + cost[pa];
    if (o->s.n[ctx] < UINT32_MAX) o->s.n[ctx]++;
}

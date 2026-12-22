// host_shim.c - flat entry points into gw_core for the host tests (Python ctypes).
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
//
// The tests build this together with the real gw_core sources into a shared
// library. The I2C bus is a Python callback into sim/devices.py, the same chip
// models the firmware meets in QEMU.
#include "gw_battery.h"
#include "gw_dns.h"
#include "gw_ina228.h"
#include "gw_lights.h"
#include "gw_lowbatt.h"
#include "gw_power.h"
#include <string.h>

#ifdef _WIN32
#define EXPORT __declspec(dllexport)
#else
#define EXPORT __attribute__((visibility("default")))
#endif

typedef int (*py_xfer_fn)(uint8_t addr, const uint8_t *w, size_t wlen, uint8_t *r, size_t rlen);
typedef bool (*py_prepare_fn)(uint32_t ms_since_switch_off);

static py_xfer_fn py_xfer;
static py_prepare_fn py_prepare;

static int bus_xfer(void *ctx, uint8_t addr, const uint8_t *w, size_t wlen, uint8_t *r, size_t rlen)
{
    (void)ctx;
    return py_xfer(addr, w, wlen, r, rlen);
}

static bool prepare(void *ctx, uint32_t ms)
{
    (void)ctx;
    return py_prepare ? py_prepare(ms) : true;
}

static gw_i2c_t bus = {bus_xfer, NULL};
static gw_power_t power;
static gw_lights_t lights;
static gw_button_t button;
static gw_ina228_t ina;

EXPORT void host_set_bus(py_xfer_fn fn) { py_xfer = fn; }

EXPORT void host_power_init(py_prepare_fn fn, uint32_t timeout_ms)
{
    py_prepare = fn;
    gw_power_init(&power, &bus, prepare, NULL, timeout_ms);
}
EXPORT int host_power_start(uint32_t now) { return gw_power_start(&power, now); }
EXPORT int host_power_poll(uint32_t now) { return gw_power_poll(&power, now); }
EXPORT int host_power_state(void) { return power.state; }
EXPORT uint32_t host_power_restores(void) { return power.hold_restores; }
EXPORT int host_power_set_outputs(int mask, int value) { return gw_power_set_outputs(&power, (uint8_t)mask, (uint8_t)value); }
EXPORT int host_power_release_outputs(int mask) { return gw_power_release_outputs(&power, (uint8_t)mask); }
EXPORT int host_power_let_go(void) { return gw_power_let_go(&power); }
EXPORT int host_power_read_inputs(void)   // the pins, or a negative error
{
    uint8_t in;
    int err = gw_power_read_inputs(&power, &in);
    return err ? err : in;
}

EXPORT void host_lights_init(void) { gw_lights_init(&lights, &bus); button = (gw_button_t){0}; }
EXPORT int host_lights_start(void) { return gw_lights_start(&lights); }
EXPORT void host_lights_set(int which, int mode) { gw_lights_set(&lights, which, (gw_light_mode_t)mode); }
EXPORT void host_lights_flash(int which, uint32_t now, uint32_t ms) { gw_lights_flash(&lights, which, now, ms); }
EXPORT int host_lights_lit(uint32_t now) { return gw_lights_lit(&lights, now); }
EXPORT int host_lights_update(uint32_t now) { return gw_lights_update(&lights, now); }
EXPORT uint32_t host_lights_next(uint32_t now, uint32_t max) { return gw_lights_next_ms(&lights, now, max); }
EXPORT int host_button_poll(void)   // -1 bus error, 1 new press, 0 otherwise
{
    bool raw;
    if (gw_lights_read_button(&lights, &raw)) return -1;
    return gw_button_feed(&button, raw) ? 1 : 0;
}
EXPORT uint32_t host_button_presses(void) { return button.presses; }

EXPORT int host_ina_start(float r_shunt, float max_a) { return gw_ina228_start(&ina, &bus, r_shunt, max_a); }
EXPORT int host_ina_shunt_cal(void) { return ina.shunt_cal; }
EXPORT int host_ina_fresh(void)   // 1 yes, 0 not yet, or a negative error
{
    bool yes;
    int err = gw_ina228_fresh(&ina, &yes);
    return err ? err : yes;
}
EXPORT int host_ina_shutdown(void) { return gw_ina228_shutdown(&ina); }
EXPORT int host_ina_read(float out[7])
{
    gw_ina228_reading_t r;
    int err = gw_ina228_read(&ina, &r);
    if (!err) {
        out[0] = r.vbus_v; out[1] = r.vshunt_v; out[2] = r.current_a; out[3] = r.power_w;
        out[4] = r.energy_j; out[5] = r.charge_c; out[6] = r.die_c;
    }
    return err;
}

static gw_lowbatt_t guard;
EXPORT void host_lowbatt_reset(void) { guard = (gw_lowbatt_t){0}; }
EXPORT int host_lowbatt_feed(int have, float v, float i) { return gw_lowbatt_feed(&guard, have, v, i); }
EXPORT int host_lowbatt_may_start(int have, float v, float i, int was_flat) { return gw_lowbatt_may_start(have, v, i, was_flat); }

EXPORT int host_charge_decode(int stat1_high, int stat2_high) { return gw_charge_decode(stat1_high, stat2_high); }
EXPORT int host_battery_light(int charge, int have_vbat, float vbat) { return gw_battery_light((gw_charge_t)charge, have_vbat, vbat); }

// --- when the booth's WiFi is up ------------------------------------------------
#include "gw_relay.h"
static gw_relay_t relay;
EXPORT void host_relay_init(float on_w, float wake_j, float miss_j, float low_x, uint32_t hold_ms, uint32_t now)
{
    gw_opt_costs_t k = {on_w, wake_j, miss_j, low_x};
    gw_relay_init(&relay, &k, hold_ms, now);
}
EXPORT int host_relay_feed(uint32_t now, int in_use, int press, int hour, int low)
{
    return gw_relay_feed(&relay, now, in_use, press, hour, low);
}
EXPORT uint32_t host_relay_timeout(void) { return relay.quiet ? relay.choice.timeout_ms : 0; }
EXPORT uint32_t host_relay_gaps(int ctx) { return relay.opt.s.n[ctx]; }

// --- WiFi timeout optimizer -----------------------------------------------------
#include "gw_optim.h"
static gw_opt_t opt;

EXPORT void host_opt_init(float on_w, float wake_j, float miss_j, float low_x)
{
    gw_opt_costs_t k = {on_w, wake_j, miss_j, low_x};
    gw_opt_init(&opt, &k);
}
EXPORT void host_opt_params(float eta, float share, float decay, float margin, uint32_t min_gaps)
{
    opt.eta = eta; opt.share = share; opt.decay = decay; opt.margin = margin; opt.min_gaps = min_gaps;
}
EXPORT int host_opt_context(int hour, int low) { return gw_opt_context(hour, low); }
// out: timeout_ms, arm, learner_arm, preset
EXPORT void host_opt_choose(int ctx, uint32_t out[4])
{
    gw_opt_choice_t c = gw_opt_choose(&opt, ctx);
    out[0] = c.timeout_ms; out[1] = c.arm; out[2] = c.learner_arm; out[3] = c.preset;
}
EXPORT void host_opt_observe(int ctx, uint32_t arm, uint32_t learner_arm, int preset, uint32_t gap_ms)
{
    gw_opt_choice_t c = {gw_opt_arms_ms[arm], (uint8_t)arm, (uint8_t)learner_arm, preset != 0};
    gw_opt_observe(&opt, ctx, &c, gap_ms);
}
EXPORT float host_opt_cost(uint32_t timeout_ms, uint32_t gap_ms, int low) { return gw_opt_cost(&opt.costs, timeout_ms, gap_ms, low); }
EXPORT void host_opt_weights(int ctx, float out[GW_OPT_ARMS]) { for (int a = 0; a < GW_OPT_ARMS; a++) out[a] = opt.s.w[ctx][a]; }
EXPORT uint32_t host_opt_gaps(int ctx) { return opt.s.n[ctx]; }
EXPORT int host_opt_preset_arm(int band) { return opt.preset_arm[band]; }
EXPORT uint32_t host_opt_arm_ms(int arm) { return gw_opt_arms_ms[arm]; }
EXPORT int host_opt_state_size(void) { return (int)sizeof(gw_opt_state_t); }
EXPORT void host_opt_save(uint8_t *buf) { gw_opt_state_t s; gw_opt_save(&opt, &s); memcpy(buf, &s, sizeof s); }
EXPORT int host_opt_load(const uint8_t *buf) { gw_opt_state_t s; memcpy(&s, buf, sizeof s); return gw_opt_load(&opt, &s); }

EXPORT size_t host_dns_reply(const uint8_t *q, size_t qlen, uint32_t ip, uint8_t *out, size_t cap)
{
    return gw_dns_reply(q, qlen, ip, out, cap);
}

// ---- LoRa: the modem over a radio bus whose SPI and pins are Python callbacks ----
#include "gw_lora.h"
#include "gw_rnode.h"

typedef int (*py_spi_t)(const uint8_t *w, uint8_t *r, size_t n);
typedef int (*py_ctl_t)(int op);   // 0 reset, 1 read DIO1, 10 + mode: set the front end
static py_spi_t py_spi;
static py_ctl_t py_ctl;
static int h_xfer(void *c, const uint8_t *w, uint8_t *r, size_t n) { (void)c; return py_spi(w, r, n); }
static int h_ready(void *c, uint32_t ms) { (void)c; (void)ms; return 0; }
static void h_reset(void *c) { (void)c; py_ctl(0); }
static bool h_irq(void *c) { (void)c; return py_ctl(1) != 0; }
static void h_mode(void *c, int m) { (void)c; py_ctl(10 + m); }
static const gw_radio_bus_t hbus = {h_xfer, h_ready, h_reset, h_irq, h_mode, NULL};
static gw_lora_t lora;

static gw_lora_cfg_t lcfg(uint32_t freq, uint32_t bw, int sf, int cr, int dbm)
{
    gw_lora_cfg_t c = {freq, bw, (uint8_t)sf, (uint8_t)cr, (int8_t)dbm, true, true};
    return c;
}
EXPORT int host_lora_start(py_spi_t spi, py_ctl_t ctl, uint32_t freq, uint32_t bw, int sf, int cr, int dbm,
                           uint32_t seed, uint32_t now)
{
    py_spi = spi;
    py_ctl = ctl;
    gw_lora_cfg_t c = lcfg(freq, bw, sf, cr, dbm);
    return gw_lora_start(&lora, &hbus, &c, seed, now);
}
EXPORT void host_lora_stop(void) { gw_lora_stop(&lora); }
EXPORT int host_lora_park(void) { return gw_lora_park(&hbus); }   // after host_lora_start
EXPORT int host_lora_send(const uint8_t *p, size_t n) { return gw_lora_send(&lora, p, n); }
EXPORT size_t host_lora_poll(uint32_t now, uint8_t *out) { return gw_lora_poll(&lora, now, out); }
EXPORT void host_lora_stats(gw_lora_stats_t *s) { *s = lora.stats; }
EXPORT int host_lora_state(void) { return (int)lora.state; }
EXPORT uint32_t host_lora_slot_ms(void) { return lora.slot_ms; }
EXPORT uint32_t host_lora_bitrate(uint32_t bw, int sf, int cr) { gw_lora_cfg_t c = lcfg(915000000, bw, sf, cr, 0); return gw_lora_bitrate(&c); }
EXPORT int host_lora_preamble(uint32_t bw, int sf, int cr) { gw_lora_cfg_t c = lcfg(915000000, bw, sf, cr, 0); return gw_lora_preamble(&c); }
EXPORT uint32_t host_lora_airtime(uint32_t bw, int sf, int cr, int pre, int len)
{
    gw_lora_cfg_t c = lcfg(915000000, bw, sf, cr, 0);
    return gw_lora_airtime_ms(&c, (uint16_t)pre, (size_t)len);
}

static gw_rnode_rx_t rnode_rx = {.seq = -1};
EXPORT int host_rnode_split(const uint8_t *p, size_t n, int header, uint8_t *out, size_t *flen)
{
    return gw_rnode_split(p, n, (uint8_t)header, (uint8_t (*)[GW_RNODE_FRAME])out, flen);
}
EXPORT void host_rnode_reset(void) { gw_rnode_rx_init(&rnode_rx); }
EXPORT size_t host_rnode_rx(const uint8_t *f, size_t n, uint8_t *out) { return gw_rnode_rx(&rnode_rx, f, n, out); }

// ---- noticing Meshtastic (gw_mesht.c, and the LoRa modem's listen-only visits) ----
#include "gw_mesht.h"
static gw_mesht_t mesht;
EXPORT void host_lora_peek(uint32_t freq, uint32_t bw, int sf, int cr, uint32_t window, uint32_t every, uint32_t now)
{
    gw_lora_peek_t p = {freq, bw, (uint8_t)sf, (uint8_t)cr, window, every};
    gw_mesht_init(&mesht);
    gw_lora_peek(&lora, &p, &mesht, now);
}
EXPORT int host_lora_peeking(void) { return lora.peeking; }
EXPORT void host_mesht_reset(void) { gw_mesht_init(&mesht); }
EXPORT void host_mesht_frame(const uint8_t *b, size_t n, int rssi, int snr_x4, uint32_t now) { gw_mesht_frame(&mesht, b, n, rssi, snr_x4, now); }
// 0 packets, 1 copies, 2 crc_errors, 3 too_short, 4 windows, 5 listened_ms, 6 nodes in the table, 7 last_ms, 8 heard_any
EXPORT uint32_t host_mesht_stat(int which)
{
    const uint32_t v[] = {mesht.packets, mesht.copies, mesht.crc_errors, mesht.too_short, mesht.windows,
                          mesht.listened_ms, mesht.count, mesht.last_ms, mesht.heard_any};
    return which >= 0 && which < (int)(sizeof v / sizeof v[0]) ? v[which] : 0;
}
// node i: id, first_ms, last_ms, packets, rssi, snr_x4, hops
EXPORT int host_mesht_node(unsigned i, int32_t *out)
{
    if (i >= mesht.count) return 0;
    const gw_mesht_node_t *n = &mesht.node[i];
    out[0] = (int32_t)n->id; out[1] = (int32_t)n->first_ms; out[2] = (int32_t)n->last_ms; out[3] = (int32_t)n->packets;
    out[4] = n->rssi; out[5] = n->snr_x4; out[6] = n->hops;
    return 1;
}
EXPORT unsigned host_mesht_nodes(uint32_t now, uint32_t within, unsigned *direct) { return gw_mesht_nodes(&mesht, now, within, direct); }
// to, from, id, hop_limit, hop_start, want_ack, via_mqtt, channel, next_hop, relay_node
EXPORT int host_mesht_parse(const uint8_t *b, size_t n, uint32_t *f)
{
    gw_mesht_hdr_t h;
    if (!gw_mesht_parse(b, n, &h)) return 0;
    f[0] = h.to; f[1] = h.from; f[2] = h.id; f[3] = h.hop_limit; f[4] = h.hop_start; f[5] = h.want_ack;
    f[6] = h.via_mqtt; f[7] = h.channel; f[8] = h.next_hop; f[9] = h.relay_node;
    return 1;
}
EXPORT int host_mesht_hops(const uint8_t *b, size_t n)
{
    gw_mesht_hdr_t h;
    return gw_mesht_parse(b, n, &h) ? gw_mesht_hops(&h) : -1;
}

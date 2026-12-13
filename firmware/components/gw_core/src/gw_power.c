// gw_power.c - the interior power switch and its safe-shutdown handshake.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
#include "gw_power.h"
#include "gw_ioexp.h"

void gw_power_init(gw_power_t *p, const gw_i2c_t *bus, gw_power_prepare_fn prepare, void *ctx,
                   uint32_t prepare_timeout_ms)
{
    *p = (gw_power_t){0};
    p->bus = bus;
    p->prepare = prepare;
    p->ctx = ctx;
    p->prepare_timeout_ms = prepare_timeout_ms;
    p->state = GW_PWR_NO_CONTROLLER;
    // Power-on state of the chip: every pin an input. The latch's low bits
    // are chosen now, so a pin made an output later starts at its safe level
    // (charging on, card off, hold on).
    p->out = GW_PWR_HOLD;
    p->cfg = 0xFF;
}

void gw_power_set_lock(gw_power_t *p, void (*lock)(void *), void (*unlock)(void *), void *ctx)
{
    p->lock = lock;
    p->unlock = unlock;
    p->lock_ctx = ctx;
}

static void L(gw_power_t *p) { if (p->lock) p->lock(p->lock_ctx); }
static void U(gw_power_t *p) { if (p->unlock) p->unlock(p->lock_ctx); }

static int fail(gw_power_t *p, int err)
{
    p->last_err = err;
    p->bus_errors++;
    return err;
}

// Write the shadow to the chip: output latch first, then direction, so a pin
// turning into an output already holds its level. Then read both back.
// Caller holds the lock.
static int write_shadow(gw_power_t *p)
{
    int err = ioexp_write(p->bus, GW_PWR_ADDR, IOEXP_REG_OUTPUT, p->out);
    if (!err) err = ioexp_write(p->bus, GW_PWR_ADDR, IOEXP_REG_CONFIG, p->cfg);
    uint8_t cfg = 0xFF, out = 0;
    if (!err) err = ioexp_read(p->bus, GW_PWR_ADDR, IOEXP_REG_CONFIG, &cfg);
    if (!err) err = ioexp_read(p->bus, GW_PWR_ADDR, IOEXP_REG_OUTPUT, &out);
    // Only the outputs' latch bits have to match; an input's latch bit is moot.
    if (!err && (cfg != p->cfg || ((out ^ p->out) & (uint8_t)~p->cfg))) err = GW_ERR_BAD;
    return err;
}

static int set_hold(gw_power_t *p)
{
    L(p);
    p->out |= GW_PWR_HOLD;
    p->cfg &= (uint8_t)~GW_PWR_HOLD;
    int err = write_shadow(p);
    U(p);
    return err ? fail(p, err) : GW_OK;
}

static int read_switch(gw_power_t *p, bool *off)
{
    uint8_t in;
    L(p);
    int err = ioexp_read(p->bus, GW_PWR_ADDR, IOEXP_REG_INPUT, &in);
    U(p);
    if (err) return fail(p, err);
    *off = (in & GW_PWR_SENSE) != 0;
    return GW_OK;
}

int gw_power_set_outputs(gw_power_t *p, uint8_t mask, uint8_t value)
{
    if (mask & GW_PWR_HOLD) return GW_ERR_BAD;
    L(p);
    p->out = (uint8_t)((p->out & ~mask) | (value & mask));
    p->cfg &= (uint8_t)~mask;
    int err = write_shadow(p);
    U(p);
    return err ? fail(p, err) : GW_OK;
}

int gw_power_release_outputs(gw_power_t *p, uint8_t mask)
{
    if (mask & GW_PWR_HOLD) return GW_ERR_BAD;
    L(p);
    p->cfg |= mask;
    int err = write_shadow(p);
    U(p);
    return err ? fail(p, err) : GW_OK;
}

int gw_power_read_inputs(gw_power_t *p, uint8_t *in)
{
    L(p);
    int err = ioexp_read(p->bus, GW_PWR_ADDR, IOEXP_REG_INPUT, in);
    U(p);
    return err ? fail(p, err) : GW_OK;
}

static void begin_shutdown(gw_power_t *p, uint32_t now_ms)
{
    p->state = GW_PWR_SHUTTING_DOWN;
    p->shutdown_start_ms = now_ms;
    p->safe = false;
}

gw_power_event_t gw_power_start(gw_power_t *p, uint32_t now_ms)
{
    if (set_hold(p)) {
        p->state = GW_PWR_NO_CONTROLLER;
        return GW_PWR_EV_NONE;
    }
    bool off = false;
    if (read_switch(p, &off)) {
        p->state = GW_PWR_RUNNING;   // holding; the next poll reads the switch again
        return GW_PWR_EV_HOLDING;
    }
    if (off) {
        // Nothing debounces a boot: with the switch off, the supply is on only
        // because of the hold latch or USB, and either way the job is to finish.
        p->off_reads = GW_PWR_OFF_READS;
        begin_shutdown(p, now_ms);
        return GW_PWR_EV_SHUTDOWN_STARTED;
    }
    p->state = GW_PWR_RUNNING;
    return GW_PWR_EV_HOLDING;
}

gw_power_event_t gw_power_poll(gw_power_t *p, uint32_t now_ms)
{
    if (p->state == GW_PWR_NO_CONTROLLER)
        return gw_power_start(p, now_ms);

    bool off;
    if (read_switch(p, &off))
        return GW_PWR_EV_NONE;
    if (off) {
        p->on_reads = 0;
        if (p->off_reads < 255) p->off_reads++;
    } else {
        p->off_reads = 0;
        if (p->on_reads < 255) p->on_reads++;
    }

    gw_power_event_t ev = GW_PWR_EV_NONE;

    // A glitch on the 3.3 V rail resets the expander to all-inputs, which
    // drops the hold (and charge-off, and the card's power) without a word.
    // Check it is still set while it matters, and put everything back.
    if (p->state == GW_PWR_RUNNING || p->state == GW_PWR_SHUTTING_DOWN) {
        uint8_t cfg;
        L(p);
        int err = ioexp_read(p->bus, GW_PWR_ADDR, IOEXP_REG_CONFIG, &cfg);
        U(p);
        if (err) {
            fail(p, err);
        } else if (cfg & GW_PWR_HOLD) {
            if (!set_hold(p)) {
                p->hold_restores++;
                ev = GW_PWR_EV_HOLD_RESTORED;
            }
        }
    }

    switch (p->state) {
    case GW_PWR_RUNNING:
        if (p->off_reads >= GW_PWR_OFF_READS) {
            begin_shutdown(p, now_ms);
            return GW_PWR_EV_SHUTDOWN_STARTED;
        }
        return ev;

    case GW_PWR_SHUTTING_DOWN: {
        // Switching back on part-way doesn't cancel: the shutdown finishes, the
        // switch keeps the supply on, and RELEASED -> RESTART boots cleanly.
        uint32_t elapsed = now_ms - p->shutdown_start_ms;
        if (!p->safe)
            p->safe = p->prepare ? p->prepare(p->ctx, elapsed) : true;
        if (!p->safe && elapsed < p->prepare_timeout_ms)
            return ev;
        L(p);
        p->out &= (uint8_t)~GW_PWR_HOLD;
        int err = ioexp_write(p->bus, GW_PWR_ADDR, IOEXP_REG_OUTPUT, p->out);
        if (err) p->out |= GW_PWR_HOLD;   // still holding: the next poll tries again
        U(p);
        if (err) {
            fail(p, err);   // try again on the next poll
            return ev;
        }
        p->state = GW_PWR_RELEASED;
        p->on_reads = 0;
        return GW_PWR_EV_RELEASED;
    }

    case GW_PWR_RELEASED:
        // Still alive, so USB is powering the Heltec. Stay halted until the
        // switch comes back on, then ask for a clean restart.
        if (p->on_reads >= GW_PWR_OFF_READS) return GW_PWR_EV_RESTART;
        return ev;

    default:
        return ev;
    }
}

const char *gw_power_state_name(gw_power_state_t s)
{
    switch (s) {
    case GW_PWR_NO_CONTROLLER: return "no-controller";
    case GW_PWR_RUNNING:       return "running";
    case GW_PWR_SHUTTING_DOWN: return "shutting-down";
    case GW_PWR_RELEASED:      return "released";
    }
    return "?";
}

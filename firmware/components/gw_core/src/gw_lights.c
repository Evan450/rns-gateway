// gw_lights.c - light patterns and the booth button, over the TCA9534.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
#include "gw_lights.h"
#include "gw_ioexp.h"

void gw_lights_init(gw_lights_t *l, const gw_i2c_t *bus)
{
    *l = (gw_lights_t){0};
    l->bus = bus;
    l->written = -1;
}

int gw_lights_start(gw_lights_t *l)
{
    // Latch "all off" before the pins become outputs, so nothing flashes.
    int err = ioexp_write(l->bus, GW_LIGHTS_ADDR, IOEXP_REG_OUTPUT, 0xFF);
    if (!err) err = ioexp_write(l->bus, GW_LIGHTS_ADDR, IOEXP_REG_POLARITY, 0x00);
    if (!err) err = ioexp_write(l->bus, GW_LIGHTS_ADDR, IOEXP_REG_CONFIG, 0xF0);
    l->ready = (err == GW_OK);
    l->written = l->ready ? 0xFF : -1;
    return err;
}

void gw_lights_set(gw_lights_t *l, int which, gw_light_mode_t mode)
{
    if (which >= 0 && which < GW_LIGHT_COUNT) l->mode[which] = mode;
}

void gw_lights_flash(gw_lights_t *l, int which, uint32_t now_ms, uint32_t ms)
{
    if (which >= 0 && which < GW_LIGHT_COUNT) l->flash_until[which] = now_ms + ms;
}

static void pattern(gw_light_mode_t mode, uint32_t *every, uint32_t *on)
{
    switch (mode) {
    case GW_LIGHT_SLOW: *every = GW_LIGHT_SLOW_MS; *on = GW_LIGHT_SLOW_ON_MS; break;
    case GW_LIGHT_FAST: *every = GW_LIGHT_FAST_MS; *on = GW_LIGHT_FAST_MS / 2; break;
    case GW_LIGHT_BLIP: *every = GW_LIGHT_BLIP_MS; *on = GW_LIGHT_BLIP_ON_MS; break;
    default:            *every = 1; *on = mode == GW_LIGHT_ON; break;
    }
}

uint8_t gw_lights_lit(const gw_lights_t *l, uint32_t now_ms)
{
    uint8_t lit = 0;
    for (int i = 0; i < GW_LIGHT_COUNT; i++) {
        uint32_t every, on;
        pattern(l->mode[i], &every, &on);
        if (now_ms % every < on || (int32_t)(l->flash_until[i] - now_ms) > 0)   // wrap-safe
            lit |= (uint8_t)(1u << i);
    }
    return lit;
}

uint32_t gw_lights_next_ms(const gw_lights_t *l, uint32_t now_ms, uint32_t max_ms)
{
    uint32_t next = max_ms;
    for (int i = 0; i < GW_LIGHT_COUNT; i++) {
        uint32_t every, on, wait = max_ms;
        pattern(l->mode[i], &every, &on);
        int32_t flash = (int32_t)(l->flash_until[i] - now_ms);
        if (flash > 0) wait = (uint32_t)flash;
        else if (every > 1) wait = now_ms % every < on ? on - now_ms % every : every - now_ms % every;
        if (wait < next) next = wait;
    }
    return next;
}

int gw_lights_update(gw_lights_t *l, uint32_t now_ms)
{
    return gw_lights_show(l, gw_lights_lit(l, now_ms));
}

int gw_lights_show(gw_lights_t *l, uint8_t lit)
{
    if (!l->ready) {
        int err = gw_lights_start(l);
        if (err) return err;
    }
    uint8_t out = (uint8_t)(0xF0 | (~lit & 0x0F));   // low = lit
    if (out == l->written) return GW_OK;
    int err = ioexp_write(l->bus, GW_LIGHTS_ADDR, IOEXP_REG_OUTPUT, out);
    if (err) {
        l->ready = false;   // unplugged or reset: configure it again next time
        return err;
    }
    l->written = out;
    return GW_OK;
}

int gw_lights_read_button(gw_lights_t *l, bool *pressed)
{
    uint8_t in;
    int err = ioexp_read(l->bus, GW_LIGHTS_ADDR, IOEXP_REG_INPUT, &in);
    if (err) return err;
    *pressed = (in & GW_LIGHTS_BTN) == 0;
    return GW_OK;
}

bool gw_button_feed(gw_button_t *b, bool raw_pressed)
{
    if (raw_pressed == b->pressed) {
        b->count = 0;
        return false;
    }
    if (++b->count < 2) return false;
    b->count = 0;
    b->pressed = raw_pressed;
    if (raw_pressed) {
        b->presses++;
        return true;
    }
    return false;
}

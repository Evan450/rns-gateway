// gw_power.h - the interior power switch and its safe-shutdown handshake.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
//
// The hardware (hardware/README.md, "Power switch and safe shutdown"): SW2 on
// powers the Heltec at once, in hardware. SW2 off cuts nothing by itself: the
// supply stays on only while the carrier's TCA9534 at 0x21 drives PWR_HOLD
// (P1) high. P0 reads the switch, 0 = on. So turning the box off is the
// firmware's job: notice the switch, finish anything that writes flash, then
// drop the hold.
//
// The expander's output latch survives an ESP32 reset, so a watchdog reboot in
// the middle of a shutdown comes back up still powered, sees the switch off,
// and finishes the job. That works because the expander runs from the GNSS
// port's always-on 3.3 V (pin 6). Until carrier rev C it was on pin 7, which
// the Heltec switches off whenever the ESP32 resets, and the hold went with it.
//
// Carrier rev B put the charger's charge-off and status lines and the microSD
// card's power and detect on the same chip (rev A had a 4-bit PCA9536 with the
// same registers at 0x41). This module owns the chip: everything else reaches
// its pins through gw_power_set_outputs() and gw_power_read_inputs(), which
// keep a shadow of the output and direction registers so that no caller's
// write can undo another's.
#pragma once
#include "gw_bus.h"

#define GW_PWR_ADDR       0x21
#define GW_PWR_SENSE      (1u << 0)   // P0, input: 1 = switch off
#define GW_PWR_HOLD       (1u << 1)   // P1, output: 1 = keep the supply on
#define GW_IO_CHG_OFF     (1u << 2)   // P2, output: 1 = charger off (input = on, via R5)
#define GW_IO_STAT1       (1u << 3)   // P3, input: BQ24650 STAT1, 0 = charging
#define GW_IO_STAT2       (1u << 4)   // P4, input: BQ24650 STAT2, 0 = charge done
#define GW_IO_SD_EN       (1u << 5)   // P5, output: 1 = card powered (input = off, via R27)
#define GW_IO_SD_CDN      (1u << 6)   // P6, input: 0 = a card is in the socket
#define GW_PWR_OFF_READS  2           // consecutive readings before acting: 400 ms at 200 ms polls

typedef enum {
    GW_PWR_NO_CONTROLLER = 0,  // the expander isn't answering, so nothing holds the power on
    GW_PWR_RUNNING,            // holding; the switch is on
    GW_PWR_SHUTTING_DOWN,      // the switch is off; waiting for prepare() to say it's safe
    GW_PWR_RELEASED,           // hold dropped. Still alive only because USB powers the Heltec
} gw_power_state_t;

typedef enum {
    GW_PWR_EV_NONE = 0,
    GW_PWR_EV_HOLDING,           // the hold is set (at start, or once the expander first answers)
    GW_PWR_EV_SHUTDOWN_STARTED,  // the switch went off (or was already off at boot)
    GW_PWR_EV_RELEASED,          // the hold was dropped: on battery, power is gone by now
    GW_PWR_EV_RESTART,           // released, then the switch came back on: restart cleanly
    GW_PWR_EV_HOLD_RESTORED,     // found the expander reset (hold lost) and set it all again
} gw_power_event_t;

// Called on every poll once the switch is off, until it returns true ("safe to
// cut power"). It must not block: do a step of the work and come back.
typedef bool (*gw_power_prepare_fn)(void *ctx, uint32_t ms_since_switch_off);

typedef struct {
    const gw_i2c_t *bus;
    gw_power_prepare_fn prepare;
    void *ctx;
    uint32_t prepare_timeout_ms;   // cut power after this even if prepare() never said yes

    gw_power_state_t state;
    uint8_t off_reads, on_reads;
    bool safe;                     // prepare() has said yes
    uint32_t shutdown_start_ms;
    uint32_t hold_restores;        // how many times the hold had to be put back
    uint32_t bus_errors;
    int last_err;

    uint8_t out, cfg;              // shadow of the output and direction registers
    void (*lock)(void *);          // optional: held around every use of the chip
    void (*unlock)(void *);
    void *lock_ctx;
} gw_power_t;

void gw_power_init(gw_power_t *p, const gw_i2c_t *bus, gw_power_prepare_fn prepare, void *ctx,
                   uint32_t prepare_timeout_ms);

// Take the hold and read the switch. Call as early as possible after boot,
// before anything writes flash. If the switch already reads off (a watchdog
// reboot mid-shutdown, or running on USB), the shutdown starts at once.
gw_power_event_t gw_power_start(gw_power_t *p, uint32_t now_ms);

// Call about every 200 ms.
gw_power_event_t gw_power_poll(gw_power_t *p, uint32_t now_ms);

// Drop the hold without a shutdown, for a box about to sleep with nothing open:
// SW2 keeps it powered, and switching it off then cuts the power at once, with
// nobody awake to do it. The next boot takes the hold again.
int gw_power_let_go(gw_power_t *p);

// Give the module a lock when more than one task uses the chip (call before start).
void gw_power_set_lock(gw_power_t *p, void (*lock)(void *), void (*unlock)(void *), void *ctx);

// Make the pins in mask outputs driving value's bits. The latch is written
// before the direction, so a pin never drives the wrong level, even briefly.
// PWR_HOLD is refused here: only the shutdown handshake moves it.
int gw_power_set_outputs(gw_power_t *p, uint8_t mask, uint8_t value);

// Return the pins in mask to inputs (their pull resistors decide the level).
int gw_power_release_outputs(gw_power_t *p, uint8_t mask);

// The levels on all eight pins.
int gw_power_read_inputs(gw_power_t *p, uint8_t *in);

const char *gw_power_state_name(gw_power_state_t s);

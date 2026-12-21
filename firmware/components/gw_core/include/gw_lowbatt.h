// gw_lowbatt.h - stop before the cell is too flat for the sun to bring it back.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
//
// The BQ24650 treats a cell under about 3.03 V (VFB below 1.55 V through R8
// and R9) as damaged. It gives it 100 mA for 30 minutes, and if that hasn't
// brought it back it stops until the panel loses the sun and gets it again.
// The box hangs on the same node and takes 75 to 170 mA by itself, so a box
// that ran its cell down that far would eat the recovery current every
// morning and never start charging again. Nothing in hardware stops it: with
// SW2 on, Q6 is on, and U2 only cuts off at 2.4 V, to save the cell.
//
// So the firmware stops first. Under GW_LOWBATT_STOP_V it closes everything
// and sleeps, waking now and then to look, and starts again only once the cell
// has GW_LOWBATT_START_V. The gap between the two keeps a cell that springs
// back when the load goes from starting the box just to stop it again.
//
// Both voltages are the INA228's, after Q6 and R17, with the box drawing: a
// few hundredths of a volt under the cell's own.
#pragma once
#include <stdbool.h>
#include <stdint.h>

#define GW_LOWBATT_STOP_V   3.20f
#define GW_LOWBATT_START_V  3.50f
#define GW_LOWBATT_MIN_V    2.00f    // U2 cuts the cell off at 2.4 V: less than this isn't a cell
#define GW_LOWBATT_LOAD_A   0.005f   // drawing less than this from the cell means USB powers the box
#define GW_LOWBATT_READS    3        // in a row, so a transmission's dip doesn't count

typedef struct {
    uint8_t low_reads;
} gw_lowbatt_t;

// Feed it every battery reading while running. True: the cell is flat, stop now.
bool gw_lowbatt_feed(gw_lowbatt_t *g, bool have, float vbat_v, float current_a);

// Asked once at boot, before anything draws much. was_flat: the last stop was
// this guard's, so the cell has to have recovered, not just be above the stop.
bool gw_lowbatt_may_start(bool have, float vbat_v, float current_a, bool was_flat);

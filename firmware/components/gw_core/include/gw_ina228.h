// gw_ina228.h - the INA228 power monitor on the carrier (0x40), across R17 in the Heltec's supply.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
//
// Scaling from TI's datasheet (SLYS021A), checked 2026-12-08:
//   CURRENT_LSB = max current / 2^19
//   SHUNT_CAL   = 13107.2e6 x CURRENT_LSB x R_SHUNT   (x4 when ADCRANGE = 1)
//   VBUS 195.3125 uV/LSB, VSHUNT 312.5 nV/LSB (ADCRANGE = 0), DIETEMP 7.8125 m°C/LSB
//   power = 3.2 x CURRENT_LSB x POWER, energy = 16 x 3.2 x CURRENT_LSB x ENERGY,
//   charge = CURRENT_LSB x CHARGE
// VSHUNT, VBUS and CURRENT are 20-bit values in bits 23..4 of 24-bit registers;
// POWER uses all 24 bits; ENERGY and CHARGE are 40 bits. All are MSB first.
#pragma once
#include "gw_bus.h"

#define GW_INA228_ADDR       0x40
#define GW_INA228_SHUNT_OHM  0.1f    // R17
#define GW_INA228_MAX_AMP    1.0f    // gives CURRENT_LSB 1.907 uA and SHUNT_CAL exactly 2500

enum {
    INA228_CONFIG = 0x00, INA228_ADC_CONFIG = 0x01, INA228_SHUNT_CAL = 0x02,
    INA228_VSHUNT = 0x04, INA228_VBUS = 0x05, INA228_DIETEMP = 0x06, INA228_CURRENT = 0x07,
    INA228_POWER = 0x08, INA228_ENERGY = 0x09, INA228_CHARGE = 0x0A, INA228_DIAG_ALRT = 0x0B,
    INA228_MANUFACTURER_ID = 0x3E, INA228_DEVICE_ID = 0x3F,
};

// Continuous bus + shunt + temperature, 1052 us per conversion, 64-sample average:
// a new set of readings every 202 ms.
#define GW_INA228_ADC_CONFIG 0xFB6B

typedef struct {
    float vbus_v, vshunt_v, current_a, power_w, energy_j, charge_c, die_c;
} gw_ina228_reading_t;

typedef struct {
    const gw_i2c_t *bus;
    float r_shunt, current_lsb;
    uint16_t shunt_cal;
    bool ready;
} gw_ina228_t;

// Checks it really is an INA228, then programs the ADC and the calibration.
int gw_ina228_start(gw_ina228_t *m, const gw_i2c_t *bus, float r_shunt_ohm, float max_current_a);
int gw_ina228_read(gw_ina228_t *m, gw_ina228_reading_t *out);
// Has it finished a set of readings since it was started, or since this was
// last asked? Until then gw_ina228_read() returns what was there before: one
// quick, unaveraged set after power-up, or readings from before the ESP32 slept.
int gw_ina228_fresh(gw_ina228_t *m, bool *yes);
// Stop converting, for as long as the ESP32 sleeps. gw_ina228_start() wakes it.
int gw_ina228_shutdown(gw_ina228_t *m);

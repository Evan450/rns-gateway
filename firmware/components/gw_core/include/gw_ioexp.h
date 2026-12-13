// gw_ioexp.h - PCA9536 / TCA9534 I/O expanders: the same four registers, 4 or 8 bits wide.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
#pragma once
#include "gw_bus.h"

#define IOEXP_REG_INPUT    0x00   // pin levels, read-only
#define IOEXP_REG_OUTPUT   0x01   // output latch; power-on 0xFF
#define IOEXP_REG_POLARITY 0x02   // input inversion; power-on 0x00
#define IOEXP_REG_CONFIG   0x03   // 1 = input; power-on 0xFF (every pin an input)

int ioexp_read(const gw_i2c_t *bus, uint8_t addr, uint8_t reg, uint8_t *val);
int ioexp_write(const gw_i2c_t *bus, uint8_t addr, uint8_t reg, uint8_t val);

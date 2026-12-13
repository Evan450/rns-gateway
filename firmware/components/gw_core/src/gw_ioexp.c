// gw_ioexp.c - register access for the PCA9536 and TCA9534 I/O expanders.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
#include "gw_ioexp.h"

int ioexp_read(const gw_i2c_t *bus, uint8_t addr, uint8_t reg, uint8_t *val)
{
    return gw_i2c_xfer(bus, addr, &reg, 1, val, 1);
}

int ioexp_write(const gw_i2c_t *bus, uint8_t addr, uint8_t reg, uint8_t val)
{
    uint8_t w[2] = {reg, val};
    return gw_i2c_xfer(bus, addr, w, 2, NULL, 0);
}

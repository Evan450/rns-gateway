// gw_board.h - the few things the app needs from the board, real or simulated.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
//
// board_hw.c drives the Heltec's I2C controller and GPIOs; board_sim.c (built
// with CONFIG_GW_SIM, for QEMU) sends the same requests over a UART to
// sim/boardsim.py. Exactly one of them is compiled in.
#pragma once
#include "esp_err.h"
#include "gw_bus.h"

esp_err_t gw_board_init(void);
const gw_i2c_t *gw_board_i2c(void);   // thread-safe: one transaction at a time
void gw_board_rail(bool on);          // the GNSS port's switched 3.3 V: the carrier's chips
// Carrier rev B moved charge-off and the charger's status lines onto the
// carrier's I2C expander (gw_power.h), so the board layer no longer has them.
const gw_radio_bus_t *gw_board_radio(void);   // the LoRa radio and its front end; NULL if none
const char *gw_board_name(void);

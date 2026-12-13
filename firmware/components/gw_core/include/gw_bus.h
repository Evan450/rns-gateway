// gw_bus.h - the I2C bus the board code talks through, as a plain function pointer.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
//
// Nothing in gw_core knows whether the bus is the ESP32-S3's I2C controller, a
// tunnel to the board simulator over a UART (in QEMU, which has no I2C
// controller for the S3), or Python models called from host tests. Each is just
// an xfer function.
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

enum {
    GW_OK = 0,
    GW_ERR_NACK = -1,   // nobody answered at that address
    GW_ERR_IO = -2,     // the bus itself failed (timeout, arbitration, tunnel down)
    GW_ERR_BAD = -3,    // the device answered with something impossible
};

typedef struct {
    // Write wlen bytes, then (repeated start) read rlen bytes. Either may be 0.
    int (*xfer)(void *ctx, uint8_t addr, const uint8_t *w, size_t wlen, uint8_t *r, size_t rlen);
    void *ctx;
} gw_i2c_t;

static inline int gw_i2c_xfer(const gw_i2c_t *b, uint8_t addr, const uint8_t *w, size_t wlen,
                              uint8_t *r, size_t rlen)
{
    return b->xfer(b->ctx, addr, w, wlen, r, rlen);
}

// The LoRa radio (an SX1262) and the RF front end around it. Like the I2C bus:
// the real SPI controller, the simulator tunnel, or Python in the host tests.
enum { GW_RF_OFF = 0, GW_RF_RX = 1, GW_RF_TX = 2 };
typedef struct {
    // One SPI transaction with chip select held: n bytes out, n bytes in.
    int (*xfer)(void *ctx, const uint8_t *w, uint8_t *r, size_t n);
    // Wait for the radio's BUSY line to go low, up to ms. GW_ERR_IO on timeout.
    int (*wait_ready)(void *ctx, uint32_t ms);
    void (*reset)(void *ctx);           // pulse NRESET, then wait for the chip to come up
    bool (*irq)(void *ctx);             // DIO1's level: something in the IRQ status wants reading
    void (*rf_mode)(void *ctx, int mode);   // the front end: GW_RF_OFF, GW_RF_RX or GW_RF_TX
    void *ctx;
} gw_radio_bus_t;

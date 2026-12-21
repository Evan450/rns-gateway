// board_sim.c - the simulated board: I2C and GPIO requests as text lines on a UART.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
//
// QEMU's ESP32-S3 has no I2C controller, so in the emulator every bus
// transaction goes to sim/boardsim.py, which answers from its chip models.
// Each line starts with a sequence number the reply must echo:
//
//   <seq> H                      -> <seq> A <name>    hello; tells the sim the ESP just reset
//   <seq> I <addr> <whex|-> <n>  -> <seq> A <rhex|->  I2C write, then read n bytes;
//                                   <seq> N            no acknowledge
//   <seq> S <whex>               -> <seq> A <rhex>    one SPI transaction with the SX1262
//   <seq> R RESET                -> <seq> A           pulse the radio's NRESET
//   <seq> R IRQ                  -> <seq> A <0|1>     the radio's DIO1
//   <seq> R MODE <0|1|2>         -> <seq> A           the RF front end: off, receive, transmit
//   <seq> Z <seconds>            -> no reply          deep sleep: the sim stops the ESP32 and
//                                                     boots it again when the time is up
//
// The sequence number is there because a reset can strike mid-line: the half
// line left behind merges with the next request, and an untagged protocol then
// pairs every later reply with the wrong request. Replies with the wrong
// number are thrown away. Found when a panic in the middle of a write left the
// simulator and the firmware one reply out of step.
//
// Everything above this file - drivers, register maps, the shutdown logic - is
// the code that will run on the real board.
#include "sdkconfig.h"
#if CONFIG_GW_SIM
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "driver/uart.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "gw_board.h"

#define PORT CONFIG_GW_SIM_UART
static const char *TAG = "board";
static SemaphoreHandle_t s_lock;

static uint16_t s_seq;

#define LINE 600   // the longest request: an SPI write of a whole LoRa frame, in hex

// Send one request line and wait for its reply; the reply text after the
// sequence number goes into `reply`. Caller holds s_lock.
static int request(const char *line, char *reply, size_t cap)
{
    char buf[LINE];
    uint16_t seq = ++s_seq;
    int k = snprintf(buf, sizeof buf, "%u %s\n", seq, line);
    if (k <= 0 || (size_t)k >= sizeof buf) return GW_ERR_BAD;
    uart_flush_input(PORT);
    uart_write_bytes(PORT, buf, k);
    TickType_t deadline = xTaskGetTickCount() + pdMS_TO_TICKS(500);
    size_t n = 0;
    for (;;) {
        TickType_t now = xTaskGetTickCount();
        if ((int32_t)(deadline - now) <= 0) return GW_ERR_IO;
        uint8_t c;
        if (uart_read_bytes(PORT, &c, 1, deadline - now) != 1) return GW_ERR_IO;
        if (c == '\r') continue;
        if (c != '\n') {
            if (n + 1 < sizeof buf) buf[n++] = (char)c;
            continue;
        }
        buf[n] = 0;
        n = 0;
        char *rest;
        unsigned long got = strtoul(buf, &rest, 10);
        if (rest == buf || got != seq) continue;   // stale or garbled: not ours
        while (*rest == ' ') rest++;
        snprintf(reply, cap, "%s", rest);
        return GW_OK;
    }
}

static int hexval(char c)
{
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}

static int sim_xfer(void *ctx, uint8_t addr, const uint8_t *w, size_t wlen, uint8_t *r, size_t rlen)
{
    (void)ctx;
    char line[160], reply[160];
    if (wlen > 32 || rlen > 32) return GW_ERR_BAD;
    int k = snprintf(line, sizeof line, "I %02x ", addr);
    if (!wlen) line[k++] = '-';
    for (size_t i = 0; i < wlen; i++) k += snprintf(line + k, sizeof line - k, "%02x", w[i]);
    snprintf(line + k, sizeof line - k, " %u", (unsigned)rlen);

    xSemaphoreTake(s_lock, portMAX_DELAY);
    int err = request(line, reply, sizeof reply);
    xSemaphoreGive(s_lock);
    if (err) return err;
    if (reply[0] == 'N') return GW_ERR_NACK;
    if (reply[0] != 'A') return GW_ERR_IO;
    const char *p = reply + 1;
    while (*p == ' ') p++;
    for (size_t i = 0; i < rlen; i++) {
        int hi = hexval(p[2 * i]), lo = hi < 0 ? -1 : hexval(p[2 * i + 1]);
        if (hi < 0 || lo < 0) return GW_ERR_IO;
        r[i] = (uint8_t)(hi << 4 | lo);
    }
    return GW_OK;
}

static gw_i2c_t s_i2c = {sim_xfer, NULL};

static int simple(const char *line, char *reply, size_t cap)
{
    xSemaphoreTake(s_lock, portMAX_DELAY);
    int err = request(line, reply, cap);
    xSemaphoreGive(s_lock);
    if (!err && reply[0] != 'A') err = GW_ERR_IO;
    return err;
}

// ---- the LoRa radio --------------------------------------------------------------------

static int sim_spi(void *ctx, const uint8_t *w, uint8_t *r, size_t n)
{
    (void)ctx;
    static char line[LINE], reply[LINE];   // only the node task talks to the radio
    if (2 * n + 4 > LINE) return GW_ERR_BAD;
    int k = snprintf(line, sizeof line, "S ");
    for (size_t i = 0; i < n; i++) k += snprintf(line + k, sizeof line - k, "%02x", w[i]);
    int err = simple(line, reply, sizeof reply);
    if (err) return err;
    const char *p = reply + 1;
    while (*p == ' ') p++;
    for (size_t i = 0; i < n; i++) {
        int hi = hexval(p[2 * i]), lo = hi < 0 ? -1 : hexval(p[2 * i + 1]);
        if (hi < 0 || lo < 0) return GW_ERR_IO;
        r[i] = (uint8_t)(hi << 4 | lo);
    }
    return GW_OK;
}

// The model answers every command at once, so BUSY is never high.
static int sim_ready(void *ctx, uint32_t ms) { (void)ctx; (void)ms; return GW_OK; }

static void sim_reset(void *ctx)
{
    (void)ctx;
    char reply[16];
    simple("R RESET", reply, sizeof reply);
}

static bool sim_irq(void *ctx)
{
    (void)ctx;
    char reply[16];
    return simple("R IRQ", reply, sizeof reply) == GW_OK && reply[2] == '1';
}

static void sim_mode(void *ctx, int mode)
{
    (void)ctx;
    char line[16], reply[16];
    snprintf(line, sizeof line, "R MODE %d", mode);
    simple(line, reply, sizeof reply);
}

static const gw_radio_bus_t s_radio = {sim_spi, sim_ready, sim_reset, sim_irq, sim_mode, NULL};

const gw_radio_bus_t *gw_board_radio(void) { return &s_radio; }

esp_err_t gw_board_init(void)
{
    s_lock = xSemaphoreCreateMutex();
    uart_config_t cfg = {
        .baud_rate = 115200,
        .data_bits = UART_DATA_8_BITS,
        .parity = UART_PARITY_DISABLE,
        .stop_bits = UART_STOP_BITS_1,
        .flow_ctrl = UART_HW_FLOWCTRL_DISABLE,
        .source_clk = UART_SCLK_DEFAULT,
    };
    esp_err_t err = uart_driver_install(PORT, 1024, 0, 0, NULL, 0);
    if (!err) err = uart_param_config(PORT, &cfg);
    if (err) return err;
    char reply[64];
    uart_write_bytes(PORT, "\n", 1);   // end any half line a reset left behind
    for (int tries = 0; tries < 10; tries++) {
        if (simple("H", reply, sizeof reply) == GW_OK) {
            ESP_LOGI(TAG, "simulated board: %s", reply + 2);
            return ESP_OK;
        }
    }
    ESP_LOGE(TAG, "no answer from the board simulator on UART%d", PORT);
    return ESP_ERR_TIMEOUT;
}

const gw_i2c_t *gw_board_i2c(void) { return &s_i2c; }

void gw_board_deep_sleep(uint32_t seconds)
{
    char line[24], reply[16];
    snprintf(line, sizeof line, "Z %lu", (unsigned long)seconds);
    for (;;) simple(line, reply, sizeof reply);
}

const char *gw_board_name(void) { return "qemu-sim"; }
#endif

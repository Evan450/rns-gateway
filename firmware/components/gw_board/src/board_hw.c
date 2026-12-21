// board_hw.c - the real board: the ESP32-S3's I2C controller and GPIOs on the GNSS port.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
//
// Builds, but has never run: there is no board yet. The pins come from
// Kconfig (main/Kconfig.projbuild), read off Heltec's V4.2 and V4.3 schematics.
#include "sdkconfig.h"
#if !CONFIG_GW_SIM
#include "driver/gpio.h"
#include "driver/i2c_master.h"
#include "driver/spi_master.h"
#include "esp_log.h"
#include "esp_rom_sys.h"
#include "esp_sleep.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "gw_board.h"

static const char *TAG = "board";
static i2c_master_bus_handle_t s_bus;
static void radio_init(void);
static SemaphoreHandle_t s_lock;
static struct { uint8_t addr; i2c_master_dev_handle_t dev; } s_devs[8];

static i2c_master_dev_handle_t dev_for(uint8_t addr)
{
    for (size_t i = 0; i < sizeof s_devs / sizeof s_devs[0]; i++) {
        if (s_devs[i].dev && s_devs[i].addr == addr) return s_devs[i].dev;
        if (!s_devs[i].dev) {
            i2c_device_config_t cfg = {
                .dev_addr_length = I2C_ADDR_BIT_LEN_7,
                .device_address = addr,
                .scl_speed_hz = 100000,
            };
            if (i2c_master_bus_add_device(s_bus, &cfg, &s_devs[i].dev) != ESP_OK) return NULL;
            s_devs[i].addr = addr;
            return s_devs[i].dev;
        }
    }
    return NULL;
}

static int hw_xfer(void *ctx, uint8_t addr, const uint8_t *w, size_t wlen, uint8_t *r, size_t rlen)
{
    (void)ctx;
    xSemaphoreTake(s_lock, portMAX_DELAY);
    i2c_master_dev_handle_t dev = dev_for(addr);
    esp_err_t err = ESP_FAIL;
    if (dev) {
        if (wlen && rlen) err = i2c_master_transmit_receive(dev, w, wlen, r, rlen, 50);
        else if (wlen)    err = i2c_master_transmit(dev, w, wlen, 50);
        else if (rlen)    err = i2c_master_receive(dev, r, rlen, 50);
        else              err = i2c_master_probe(s_bus, addr, 50);
    }
    xSemaphoreGive(s_lock);
    if (err == ESP_OK) return GW_OK;
    return err == ESP_ERR_TIMEOUT ? GW_ERR_IO : GW_ERR_NACK;
}

static gw_i2c_t s_i2c = {hw_xfer, NULL};

esp_err_t gw_board_init(void)
{
    s_lock = xSemaphoreCreateMutex();
    i2c_master_bus_config_t cfg = {
        .i2c_port = 0,
        .sda_io_num = CONFIG_GW_PIN_SDA,
        .scl_io_num = CONFIG_GW_PIN_SCL,
        .clk_source = I2C_CLK_SRC_DEFAULT,
        .glitch_ignore_cnt = 7,
        .flags.enable_internal_pullup = false,   // R18/R19 on the carrier
    };
    esp_err_t err = i2c_new_master_bus(&cfg, &s_bus);
    if (err) return err;

    radio_init();
    return ESP_OK;
}

const gw_i2c_t *gw_board_i2c(void) { return &s_i2c; }

// ---- the LoRa radio and its front end -------------------------------------------------
//
// The SX1262 sits on its own SPI bus (pins in Kconfig). In front of it the
// Heltec V4 has an RF front end whose chip changed between revisions, per
// RNode_Firmware's Boards.h and Meshtastic's heltec_v4 variant (VERIFY both
// on a board):
//   GPIO7  powers the front end (high = on), on every V4
//   GPIO2  is its enable (CSD, high = on). Read as an input just after power-up
//          it tells the two apart: high on V4.3's KCT8103L, low on V4.2's GC1109.
//   GPIO46 GC1109 only: PA mode (CPS), kept high for full power, as RNode does
//   GPIO5  KCT8103L only: CTX, low to receive through its LNA, high to transmit
// DIO2 still drives the antenna switch on both (the driver enables that).
#define FEM_POWER 7
#define FEM_CSD 2
#define FEM_CPS 46
#define FEM_CTX 5

static spi_device_handle_t s_spi;
static bool s_radio_ok, s_kct;

static int hw_spi(void *ctx, const uint8_t *w, uint8_t *r, size_t n)
{
    (void)ctx;
    spi_transaction_t t = {.length = n * 8, .tx_buffer = w, .rx_buffer = r};
    return spi_device_polling_transmit(s_spi, &t) == ESP_OK ? GW_OK : GW_ERR_IO;
}

static int hw_ready(void *ctx, uint32_t ms)
{
    (void)ctx;
    int64_t end = esp_timer_get_time() + (int64_t)ms * 1000;
    while (gpio_get_level(CONFIG_GW_PIN_LORA_BUSY)) {
        if (esp_timer_get_time() > end) return GW_ERR_IO;
        esp_rom_delay_us(20);
    }
    return GW_OK;
}

static void hw_reset(void *ctx)
{
    (void)ctx;
    gpio_set_level(CONFIG_GW_PIN_LORA_RST, 0);
    esp_rom_delay_us(1000);
    gpio_set_level(CONFIG_GW_PIN_LORA_RST, 1);
    vTaskDelay(pdMS_TO_TICKS(10));
}

static bool hw_irq(void *ctx) { (void)ctx; return gpio_get_level(CONFIG_GW_PIN_LORA_DIO1); }

static void hw_mode(void *ctx, int mode)
{
    (void)ctx;
    gpio_set_level(FEM_POWER, mode != GW_RF_OFF);
    gpio_set_level(FEM_CSD, mode != GW_RF_OFF);
    if (s_kct) gpio_set_level(FEM_CTX, mode == GW_RF_TX);
    else gpio_set_level(FEM_CPS, mode != GW_RF_OFF);
}

static const gw_radio_bus_t s_radio = {hw_spi, hw_ready, hw_reset, hw_irq, hw_mode, NULL};

static void radio_init(void)
{
    gpio_config_t out = {
        .pin_bit_mask = 1ULL << CONFIG_GW_PIN_LORA_RST | 1ULL << FEM_POWER,
        .mode = GPIO_MODE_OUTPUT,
    };
    gpio_config(&out);
    gpio_set_level(CONFIG_GW_PIN_LORA_RST, 1);
    gpio_hold_dis(CONFIG_GW_PIN_LORA_RST);   // frozen by gw_board_deep_sleep()
    gpio_hold_dis(FEM_POWER);
    gpio_config_t in = {
        .pin_bit_mask = 1ULL << CONFIG_GW_PIN_LORA_BUSY | 1ULL << CONFIG_GW_PIN_LORA_DIO1 | 1ULL << FEM_CSD,
        .mode = GPIO_MODE_INPUT,
    };
    gpio_config(&in);

    // Which front end: power it, wait, and read its enable pin before driving it
    gpio_set_level(FEM_POWER, 1);
    vTaskDelay(pdMS_TO_TICKS(5));
    s_kct = gpio_get_level(FEM_CSD);
    gpio_config_t fem = {
        .pin_bit_mask = 1ULL << FEM_CSD | 1ULL << (s_kct ? FEM_CTX : FEM_CPS),
        .mode = GPIO_MODE_OUTPUT,
    };
    gpio_config(&fem);
    hw_mode(NULL, GW_RF_OFF);
    ESP_LOGI(TAG, "LoRa front end: %s", s_kct ? "KCT8103L (V4.3)" : "GC1109 (V4.2)");

    spi_bus_config_t bus = {
        .mosi_io_num = CONFIG_GW_PIN_LORA_MOSI,
        .miso_io_num = CONFIG_GW_PIN_LORA_MISO,
        .sclk_io_num = CONFIG_GW_PIN_LORA_SCK,
        .quadwp_io_num = -1,
        .quadhd_io_num = -1,
        .max_transfer_sz = 320,
    };
    spi_device_interface_config_t dev = {
        .clock_speed_hz = 8 * 1000 * 1000,   // the SX1262 takes up to 16 MHz
        .mode = 0,
        .spics_io_num = CONFIG_GW_PIN_LORA_NSS,
        .queue_size = 1,
    };
    s_radio_ok = spi_bus_initialize(SPI2_HOST, &bus, SPI_DMA_CH_AUTO) == ESP_OK &&
                 spi_bus_add_device(SPI2_HOST, &dev, &s_spi) == ESP_OK;
    if (!s_radio_ok) ESP_LOGE(TAG, "LoRa SPI bus failed to start");
}

const gw_radio_bus_t *gw_board_radio(void) { return s_radio_ok ? &s_radio : NULL; }

void gw_board_deep_sleep(uint32_t seconds)
{
    // Asleep, the pins float unless they're frozen. V4.3's R41 pulls FEM_POWER
    // up, so the front end's supply would come back on. NRESET stays high, or
    // the radio could wake into standby. Both are RTC pins, which hold through
    // deep sleep. VERIFY: measure the box's sleep current.
    gpio_set_level(FEM_POWER, 0);
    gpio_hold_en(FEM_POWER);
    gpio_hold_en(CONFIG_GW_PIN_LORA_RST);
    esp_sleep_enable_timer_wakeup((uint64_t)seconds * 1000000);
    esp_deep_sleep_start();
}

const char *gw_board_name(void) { return "heltec-v4"; }
#endif

// sd.c - the microSD card on the carrier (rev B): power, detect, mount.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
//
// The card runs in 1-bit SD mode on the three GNSS-port pins the charger used
// to have (CLK GPIO42, CMD GPIO41, DAT0 GPIO40). Its power (U5, enabled by the
// carrier expander's P5) and its detect switch (P6) are on the carrier's I2C
// expander, reached through gw_power.
//
// What the box keeps on a card is not decided yet (hardware/SD_CARD.md lists
// the candidates and the rules for what must never go on one). This file only
// makes a card usable: it powers and mounts one when it goes in, unmounts and
// powers it off when it comes out or the box shuts down, and reports it. It
// never formats a card it can't mount: that may be someone's data.
//
// Log lines tagged "gw" starting "SD " are read by sim/test_emulator.py.
#include <string.h>
#include "driver/gpio.h"
#include "driver/sdmmc_host.h"
#include "esp_log.h"
#include "esp_vfs_fat.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "freertos/task.h"
#include "sdmmc_cmd.h"
#include "gw_app.h"

#define MOUNT_AT "/sd"

static const char *TAG = "gw";
static SemaphoreHandle_t s_mu;
static sdmmc_card_t *s_card;
static bool s_failed;      // a card is in but wouldn't mount: wait for it to come out
static bool s_stopped;     // shutting down: never mount again
static gw_sd_status_t s_st;

static void pins_released(void)
{
    // Inputs with no pulls, so nothing drives current into an unpowered card
    // through its protection diodes.
    gpio_config_t c = {
        .pin_bit_mask = (1ULL << CONFIG_GW_PIN_SD_CLK) | (1ULL << CONFIG_GW_PIN_SD_CMD) |
                        (1ULL << CONFIG_GW_PIN_SD_D0),
        .mode = GPIO_MODE_INPUT,
        .pull_up_en = GPIO_PULLUP_DISABLE,
        .pull_down_en = GPIO_PULLDOWN_DISABLE,
    };
    gpio_config(&c);
}

static void power(bool on)
{
    gw_power_t *io = gw_carrier_io();
    if (on) gw_power_set_outputs(io, GW_IO_SD_EN, GW_IO_SD_EN);
    else gw_power_set_outputs(io, GW_IO_SD_EN, 0);   // driven low, not left to R27 alone
    s_st.powered = on;
}

static void mount(void)
{
    power(true);
    vTaskDelay(pdMS_TO_TICKS(50));   // U5's soft start, then the card's own power-up

    sdmmc_host_t host = SDMMC_HOST_DEFAULT();
    host.flags = SDMMC_HOST_FLAG_1BIT;
    host.max_freq_khz = CONFIG_GW_SD_FREQ_KHZ;
    sdmmc_slot_config_t slot = SDMMC_SLOT_CONFIG_DEFAULT();
    slot.width = 1;
    slot.clk = CONFIG_GW_PIN_SD_CLK;
    slot.cmd = CONFIG_GW_PIN_SD_CMD;
    slot.d0 = CONFIG_GW_PIN_SD_D0;
    // The carrier has 10k pull-ups to the card's own rail; the chip's would
    // feed an unpowered card, so they stay off.
    esp_vfs_fat_sdmmc_mount_config_t mc = {
        .format_if_mount_failed = false,
        .max_files = 4,
        .allocation_unit_size = 16 * 1024,
    };
    esp_err_t err = esp_vfs_fat_sdmmc_mount(MOUNT_AT, &host, &slot, &mc, &s_card);
    if (err != ESP_OK) {
        ESP_LOGW(TAG, "SD mount failed: %s (left alone, not formatted)", esp_err_to_name(err));
        s_card = NULL;
        s_failed = true;
        s_st.error = err;
        pins_released();
        power(false);
        return;
    }
    // Weakest drive: slower edges ring less on the cable to the carrier
    gpio_set_drive_capability(CONFIG_GW_PIN_SD_CLK, GPIO_DRIVE_CAP_0);
    gpio_set_drive_capability(CONFIG_GW_PIN_SD_CMD, GPIO_DRIVE_CAP_0);
    gpio_set_drive_capability(CONFIG_GW_PIN_SD_D0, GPIO_DRIVE_CAP_0);

    uint64_t total = 0, free_b = 0;
    esp_vfs_fat_info(MOUNT_AT, &total, &free_b);
    s_st.mounted = true;
    s_st.error = 0;
    s_st.size_mb = (uint32_t)(total >> 20);
    s_st.free_mb = (uint32_t)(free_b >> 20);
    // The CID name is five or six bytes the maker chose; it goes into JSON, so
    // keep only what can't break a string.
    size_t k = 0;
    for (size_t i = 0; s_card->cid.name[i] && i < sizeof s_card->cid.name && k < sizeof s_st.name - 1; i++) {
        char c = s_card->cid.name[i];
        if ((c >= '0' && c <= '9') || (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z')) s_st.name[k++] = c;
    }
    s_st.name[k] = 0;
    s_st.khz = s_card->max_freq_khz;
    ESP_LOGI(TAG, "SD mounted name=%s size_mb=%lu free_mb=%lu khz=%d", s_st.name,
             (unsigned long)s_st.size_mb, (unsigned long)s_st.free_mb, s_st.khz);
}

static void unmount(const char *why)
{
    if (s_card) {
        esp_vfs_fat_sdcard_unmount(MOUNT_AT, s_card);
        s_card = NULL;
    }
    pins_released();
    power(false);
    s_st.mounted = false;
    s_st.size_mb = s_st.free_mb = 0;
    s_st.name[0] = 0;
    ESP_LOGI(TAG, "SD unmounted (%s), card power off", why);
}

static void sd_task(void *arg)
{
    (void)arg;
    for (;;) {
        uint8_t pins;
        if (gw_power_read_inputs(gw_carrier_io(), &pins) == 0) {
            bool in = !(pins & GW_IO_SD_CDN);
            xSemaphoreTake(s_mu, portMAX_DELAY);
            if (in != s_st.card_in) ESP_LOGI(TAG, "SD card %s", in ? "inserted" : "removed");
            s_st.card_in = in;
            if (!in) {
                s_failed = false;
                if (s_st.mounted || s_st.powered) unmount("card removed");
            } else if (!s_st.mounted && !s_failed && !s_stopped) {
                mount();
            }
            xSemaphoreGive(s_mu);
        }
        vTaskDelay(pdMS_TO_TICKS(1000));
    }
}

void gw_sd_start(void)
{
    s_mu = xSemaphoreCreateMutex();
    pins_released();
    xTaskCreate(sd_task, "sd", 4096, NULL, 3, NULL);
}

void gw_sd_stop(void)
{
    if (!s_mu) return;
    xSemaphoreTake(s_mu, portMAX_DELAY);
    s_stopped = true;
    if (s_st.mounted || s_st.powered) unmount("shutting down");
    xSemaphoreGive(s_mu);
}

void gw_sd_status(gw_sd_status_t *out)
{
    if (!s_mu) {
        *out = (gw_sd_status_t){0};
        return;
    }
    xSemaphoreTake(s_mu, portMAX_DELAY);
    *out = s_st;
    xSemaphoreGive(s_mu);
}

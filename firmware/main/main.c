// main.c - rns-gateway firmware: power, lights, battery, the status page and the Reticulum node.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
//
// This file keeps the box itself honest: it holds the power on, shuts down
// cleanly when the interior switch is turned off, drives the four lights and
// the booth button, and reads the battery. It also starts the Reticulum
// transport node (components/microreticulum/gw_node.cpp), which serves the
// booth's visitors, and runs the LoRa radio once it has a frequency set.
//
// Log lines tagged "gw" are a stable interface: sim/test_emulator.py reads
// them to check what the firmware did.
#include <stdio.h>
#include <string.h>
#include "esp_log.h"
#include "esp_pm.h"
#include "esp_random.h"
#include "esp_system.h"
#include "esp_task_wdt.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "freertos/task.h"
#include "nvs.h"
#include "nvs_flash.h"
#include "gw_app.h"
#include "gw_battery.h"
#include "gw_board.h"
#include "gw_ina228.h"
#include "gw_lights.h"
#include "gw_lora.h"
#include "gw_lowbatt.h"
#include "gw_power.h"
#include "gw_node.h"
#include "gw_rns.h"

static const char *TAG = "gw";

static gw_power_t s_power;
static gw_lights_t s_lights;
static gw_button_t s_button;
static gw_ina228_t s_ina;
static SemaphoreHandle_t s_lock;   // guards s_status and the lights
static SemaphoreHandle_t s_io_lock;   // guards the carrier's expander (power, charger, card)
static gw_status_t s_status;
static nvs_handle_t s_nvs;
static volatile bool s_flat;       // the battery guard says stop (telemetry_task -> power_task)
static uint8_t s_ident_key[GW_IDENT_KEY];
static gw_ident_t s_ident;

uint32_t gw_now_ms(void) { return (uint32_t)(esp_timer_get_time() / 1000); }

static void lock(void) { xSemaphoreTake(s_lock, portMAX_DELAY); }
static void unlock(void) { xSemaphoreGive(s_lock); }
static void io_lock(void *m) { xSemaphoreTake((SemaphoreHandle_t)m, portMAX_DELAY); }
static void io_unlock(void *m) { xSemaphoreGive((SemaphoreHandle_t)m); }

gw_power_t *gw_carrier_io(void) { return &s_power; }

void gw_status_get(gw_status_t *out)
{
    lock();
    *out = s_status;
    out->power_state = s_power.state;
    out->uptime_ms = gw_now_ms();
    unlock();
}

void gw_activity(void)
{
    lock();
    gw_lights_flash(&s_lights, GW_LIGHT_ACTIVITY, gw_now_ms(), 100);   // short, but longer than UI_POLL_MS or it could be missed
    s_status.requests++;
    unlock();
}

// --- boot record --------------------------------------------------------------
// "clean" in NVS says how the last run ended. It is 0 while running and set to
// something else once everything is closed, so the next boot can tell a box
// that was switched off properly from one that just lost power.
enum { RUN_CUT_SHORT = 0, RUN_SWITCHED_OFF = 1, RUN_NONE_YET = 2, RUN_FLAT_BATTERY = 3 };
static uint8_t s_last_run = RUN_NONE_YET;

static void nvs_start(void)
{
    esp_err_t err = nvs_flash_init();
    if (err == ESP_ERR_NVS_NO_FREE_PAGES || err == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        nvs_flash_erase();
        err = nvs_flash_init();
    }
    if (!err) err = nvs_open("gw", NVS_READWRITE, &s_nvs);
    if (err) {
        ESP_LOGE(TAG, "NVS unavailable: %s", esp_err_to_name(err));
        s_nvs = 0;
        return;
    }
    nvs_get_u8(s_nvs, "clean", &s_last_run);
}

static void record_run(uint8_t how)
{
    if (!s_nvs) return;
    nvs_set_u8(s_nvs, "clean", how);
    nvs_commit(s_nvs);
}

static void boot_record(void)
{
    static const char *const ends[] = {
        [RUN_CUT_SHORT] = "unclean", [RUN_SWITCHED_OFF] = "clean", [RUN_NONE_YET] = "first-boot",
        [RUN_FLAT_BATTERY] = "low-battery",
    };
    s_status.last_poweroff = s_last_run < sizeof ends / sizeof ends[0] ? ends[s_last_run] : "unknown";
    if (!s_nvs) return;
    uint32_t boots = 0;
    nvs_get_u32(s_nvs, "boots", &boots);
    boots++;
    nvs_set_u32(s_nvs, "boots", boots);
    record_run(RUN_CUT_SHORT);   // until something says otherwise
    s_status.boots = boots;

    static const char *const reasons[] = {
        [ESP_RST_UNKNOWN] = "unknown", [ESP_RST_POWERON] = "power-on", [ESP_RST_EXT] = "external",
        [ESP_RST_SW] = "software", [ESP_RST_PANIC] = "panic", [ESP_RST_INT_WDT] = "int-wdt",
        [ESP_RST_TASK_WDT] = "task-wdt", [ESP_RST_WDT] = "wdt", [ESP_RST_DEEPSLEEP] = "deep-sleep",
        [ESP_RST_BROWNOUT] = "brownout", [ESP_RST_SDIO] = "sdio",
    };
    esp_reset_reason_t r = esp_reset_reason();
    const char *why = (r < sizeof reasons / sizeof reasons[0] && reasons[r]) ? reasons[r] : "other";
    ESP_LOGI(TAG, "BOOT n=%lu last_poweroff=%s reset=%s board=%s", (unsigned long)boots,
             s_status.last_poweroff, why, gw_board_name());
}

// --- the battery guard ----------------------------------------------------------
// Why, and the voltages: gw_lowbatt.h. Stopping goes through a restart, so
// there is one way into deep sleep, from a fresh boot with nothing running.

// Start the power monitor and wait for readings of its own: until then it still
// shows whatever was there before.
static int ina_start(void)
{
    int err = gw_ina228_start(&s_ina, gw_board_i2c(), GW_INA228_SHUNT_OHM, GW_INA228_MAX_AMP);
    bool fresh = false;
    for (int i = 0; !err && !fresh && i < 25; i++) {
        vTaskDelay(pdMS_TO_TICKS(20));
        err = gw_ina228_fresh(&s_ina, &fresh);
    }
    if (!err && !fresh) err = GW_ERR_IO;
    s_ina.ready = !err;
    return err;
}

// At boot, before the radios and the network: if the cell is too flat to run
// on, go to sleep and look again later. Writes flash only the first time.
static void sleep_if_flat(void)
{
    if (s_power.state != GW_PWR_RUNNING) return;   // switched off, or no carrier to measure with
    gw_ina228_reading_t r = {0};
    bool have = ina_start() == GW_OK && gw_ina228_read(&s_ina, &r) == GW_OK;
    if (gw_lowbatt_may_start(have, r.vbus_v, r.current_a, s_last_run == RUN_FLAT_BATTERY)) return;
    if (s_last_run != RUN_FLAT_BATTERY) record_run(RUN_FLAT_BATTERY);
    ESP_LOGW(TAG, "LOWBATT vbus=%.3f: asleep for %d s", r.vbus_v, CONFIG_GW_LOWBATT_SLEEP_S);

    // Two blinks, so someone who has just switched it on knows what's wrong.
    for (int i = 0; i < 4; i++) {
        gw_lights_set(&s_lights, GW_LIGHT_BATTERY, i % 2 ? GW_LIGHT_OFF : GW_LIGHT_ON);
        gw_lights_update(&s_lights, gw_now_ms());
        vTaskDelay(pdMS_TO_TICKS(120));
    }
    if (gw_board_radio()) gw_lora_park(gw_board_radio());
    gw_ina228_shutdown(&s_ina);
    gw_power_let_go(&s_power);
    gw_board_deep_sleep(CONFIG_GW_LOWBATT_SLEEP_S);
}

static void stop_for_flat_battery(void)
{
    ESP_LOGW(TAG, "LOWBATT under %.2f V: closing everything", GW_LOWBATT_STOP_V);
    gw_wifi_save();
    gw_net_stop();
    gw_sd_stop();
    record_run(RUN_FLAT_BATTERY);
    vTaskDelay(pdMS_TO_TICKS(50));   // the console's last lines
    esp_restart();                   // into sleep_if_flat()
}

// --- shutdown -----------------------------------------------------------------

#if CONFIG_GW_TEST_HOOKS
static uint8_t test_flags(void)
{
    uint8_t reg = 0, v = 0;
    return gw_i2c_xfer(gw_board_i2c(), 0x7F, &reg, 1, &v, 1) ? 0 : v;
}
// Register 1: settings a test picks before the firmware gets going. Not one-shot.
static uint8_t test_options(void)
{
    uint8_t reg = 1, v = 0;
    return gw_i2c_xfer(gw_board_i2c(), 0x7F, &reg, 1, &v, 1) ? 0 : v;
}
#endif

// Called from the power task on every poll once the switch is off. Each call
// does one step and returns; true means it is safe to cut the power.
static bool prepare_shutdown(void *ctx, uint32_t ms)
{
    (void)ctx;
    static int step;
    switch (step) {
    case 0:
        ESP_LOGI(TAG, "SHUTDOWN begin");
        gw_wifi_save();
        gw_net_stop();   // no new requests, nothing half-sent
        gw_sd_stop();    // the card is unmounted and unpowered before the box is
        step = 1;
        return false;
    case 1:
#if CONFIG_GW_TEST_HOOKS
        uint8_t flags = test_flags();
        if (flags & 0x01) {
            ESP_LOGW(TAG, "TEST hanging in shutdown at %lu ms", (unsigned long)ms);
            for (;;) vTaskDelay(pdMS_TO_TICKS(1000));   // the task watchdog's problem now
        }
        if (flags & 0x02) {
            ESP_LOGW(TAG, "TEST crashing in shutdown at %lu ms", (unsigned long)ms);
            abort();   // panic, then reboot: what a watchdog timeout leads to
        }
#endif
        record_run(RUN_SWITCHED_OFF);
        ESP_LOGI(TAG, "SHUTDOWN safe after %lu ms", (unsigned long)ms);
        step = 2;
        return true;
    default:
        return true;
    }
}

// --- tasks --------------------------------------------------------------------

static void power_task(void *arg)
{
    (void)arg;
    esp_task_wdt_add(NULL);
    for (;;) {
        esp_task_wdt_reset();
        gw_power_event_t ev = gw_power_poll(&s_power, gw_now_ms());
        switch (ev) {
        case GW_PWR_EV_HOLDING:
            ESP_LOGI(TAG, "POWER holding");
            break;
        case GW_PWR_EV_SHUTDOWN_STARTED:
            ESP_LOGI(TAG, "POWER switch off");
            break;
        case GW_PWR_EV_RELEASED:
            ESP_LOGI(TAG, "POWER released");
            break;
        case GW_PWR_EV_RESTART:
            ESP_LOGI(TAG, "POWER switch on again: restarting");
            vTaskDelay(pdMS_TO_TICKS(50));
            esp_restart();
            break;
        case GW_PWR_EV_HOLD_RESTORED:
            ESP_LOGW(TAG, "POWER hold was lost (controller reset): restored, %lu so far",
                     (unsigned long)s_power.hold_restores);
            lock();
            s_status.faults |= GW_FAULT_HOLD_LOST;
            unlock();
            break;
        default:
            break;
        }
        if (s_flat && s_power.state == GW_PWR_RUNNING) stop_for_flat_battery();
        vTaskDelay(pdMS_TO_TICKS(200));
    }
}

// The button has no interrupt line, so it's polled: often enough that a quick
// press isn't missed, and faster for the second look that confirms one.
#define UI_POLL_MS 50
#define UI_CONFIRM_MS 25
#define UI_NO_BOARD_MS 1000

static void ui_task(void *arg)
{
    (void)arg;
    lock();
    gw_lights_flash(&s_lights, GW_LIGHT_POWER, gw_now_ms(), GW_LIGHT_GREET_MS);
    unlock();
    for (;;) {
        uint32_t now = gw_now_ms();
        lock();
        gw_light_mode_t pw = s_power.state == GW_PWR_RUNNING ? GW_LIGHT_BLIP
                           : s_power.state == GW_PWR_SHUTTING_DOWN ? GW_LIGHT_FAST
                           : s_power.state == GW_PWR_NO_CONTROLLER ? GW_LIGHT_SLOW : GW_LIGHT_OFF;
        gw_lights_set(&s_lights, GW_LIGHT_POWER, pw);
        if (pw != GW_LIGHT_BLIP) gw_lights_flash(&s_lights, GW_LIGHT_POWER, now, 0);   // it has news
        bool fault = s_status.faults || s_power.state == GW_PWR_NO_CONTROLLER;
        gw_lights_set(&s_lights, GW_LIGHT_FAULT, fault ? GW_LIGHT_SLOW : GW_LIGHT_OFF);
        uint8_t lit = gw_lights_lit(&s_lights, now);
        uint32_t wait = gw_lights_next_ms(&s_lights, now, UI_POLL_MS);
        unlock();

        // The bus is used outside the lock: the node and the web server take it
        // for every packet, and shouldn't wait for an I2C transfer.
        bool raw;
        if (gw_lights_show(&s_lights, lit) != GW_OK || gw_lights_read_button(&s_lights, &raw) != GW_OK) {
            wait = UI_NO_BOARD_MS;
        } else if (gw_button_feed(&s_button, raw)) {
            lock();
            s_status.button_presses = s_button.presses;
            gw_lights_flash(&s_lights, GW_LIGHT_ACTIVITY, now, 150);
            gw_lights_flash(&s_lights, GW_LIGHT_POWER, now, GW_LIGHT_GREET_MS);
            unlock();
            gw_wifi_press();
            ESP_LOGI(TAG, "BUTTON press n=%lu", (unsigned long)s_button.presses);
            wait = 0;
        } else if (s_button.count && wait > UI_CONFIRM_MS) {
            wait = UI_CONFIRM_MS;
        }
        TickType_t ticks = pdMS_TO_TICKS(wait);
        vTaskDelay(ticks ? ticks : 1);
    }
}

static void telemetry_task(void *arg)
{
    (void)arg;
    gw_lowbatt_t guard = {0};
    for (;;) {
        if (!s_ina.ready) {
            int err = ina_start();
            if (err) ESP_LOGW(TAG, "INA228 not found (%d)", err);
        }
        gw_ina228_reading_t r = {0};
        bool have = s_ina.ready && gw_ina228_read(&s_ina, &r) == GW_OK;
        if (gw_lowbatt_feed(&guard, have, r.vbus_v, r.current_a)) s_flat = true;
        uint8_t pins = 0xFF;   // unreadable: both status lines "high", which decodes as idle
        gw_power_read_inputs(&s_power, &pins);
        gw_charge_t chg = gw_charge_decode(pins & GW_IO_STAT1, pins & GW_IO_STAT2);

        lock();
        s_status.have_ina = have;
        if (have) s_status.ina = r;
        s_status.charge = chg;
        if (chg == GW_CHG_INVALID) s_status.faults |= GW_FAULT_CHARGER;
        else s_status.faults &= ~GW_FAULT_CHARGER;
        gw_lights_set(&s_lights, GW_LIGHT_BATTERY, gw_battery_light(chg, have, r.vbus_v));
        unlock();

        if (have)
            ESP_LOGI(TAG, "TEL vbus=%.3f i=%.5f p=%.4f q=%.3f e=%.3f t=%.2f chg=%s", r.vbus_v,
                     r.current_a, r.power_w, r.charge_c, r.energy_j, r.die_c, gw_charge_name(chg));
        else
            ESP_LOGI(TAG, "TEL no-ina chg=%s", gw_charge_name(chg));
        vTaskDelay(pdMS_TO_TICKS(CONFIG_GW_TELEMETRY_MS));
    }
}

// Reticulum runs in its own task: the C++ stack and its crypto want far
// more stack than app_main has. It first proves the stack computes what
// Python RNS computes, then runs the transport node for good.
static void rns_task(void *arg)
{
    gw_rns_selftest();
    gw_node_config_t cfg = {
        .identity_key = s_ident_key,
        .identity_note = s_ident == GW_IDENT_STORED ? "stored" : s_ident == GW_IDENT_NEW ? "new"
                                                                                         : "temporary",
        .booth_send = gw_net_booth_send,
        .activity = gw_activity,
        .uplink_host = CONFIG_GW_UPLINK_HOST,
        .uplink_port = CONFIG_GW_UPLINK_PORT,
        .radio = gw_board_radio(),
        .lora = {
            .freq_hz = CONFIG_GW_LORA_FREQ_HZ,
            .bw_hz = CONFIG_GW_LORA_BW_HZ,
            .sf = CONFIG_GW_LORA_SF,
            .cr = CONFIG_GW_LORA_CR,
            .tx_dbm = CONFIG_GW_LORA_TX_DBM,
            .tcxo = CONFIG_GW_LORA_TCXO,
            .dio2_rf_switch = true,   // the Heltec V4's antenna switch, as RNode sets it
        },
        .lora_seed = esp_random(),
        .mesht = {
            .freq_hz = CONFIG_GW_MESHT_FREQ_HZ,
            .bw_hz = CONFIG_GW_MESHT_BW_HZ,
            .sf = CONFIG_GW_MESHT_SF,
            .cr = CONFIG_GW_MESHT_CR,
            .window_ms = CONFIG_GW_MESHT_LISTEN_S * 1000u,
            .every_ms = CONFIG_GW_MESHT_EVERY_S * 1000u,
        },
    };
#if CONFIG_GW_TEST_HOOKS
    if (test_options() & 0x01) {   // so a test sees a visit within seconds, not minutes
        cfg.mesht.window_ms = 3000;
        cfg.mesht.every_ms = 10000;
        ESP_LOGW(TAG, "TEST meshtastic visits 3 s every 10 s");
    }
#endif
    gw_node_run(&cfg);   // never returns, unless the stack fails to start
    vTaskDelete(NULL);
}

void app_main(void)
{
    s_lock = xSemaphoreCreateMutex();
#if CONFIG_PM_ENABLE
    // 80 MHz is as low as the radios allow: WiFi and the buses need the 80 MHz
    // peripheral clock, which slows down with the CPU below that. No light
    // sleep: the node and the radio's interrupt line are still polled.
    esp_pm_config_t pm = {.max_freq_mhz = CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ, .min_freq_mhz = 80};
    if (esp_pm_configure(&pm) == ESP_OK) ESP_LOGI(TAG, "CPU %d MHz, %d when idle", pm.max_freq_mhz, pm.min_freq_mhz);
    else ESP_LOGW(TAG, "CPU can't slow down when idle");
#endif
    ESP_ERROR_CHECK(gw_board_init());
    // Take the hold before anything writes flash. Charging needs nothing:
    // charge-off is an input until told otherwise, and R5 holds the charger on.
    s_io_lock = xSemaphoreCreateMutex();
    gw_power_init(&s_power, gw_board_i2c(), prepare_shutdown, NULL, CONFIG_GW_SHUTDOWN_TIMEOUT_MS);
    gw_power_set_lock(&s_power, io_lock, io_unlock, s_io_lock);
    gw_power_event_t ev = gw_power_start(&s_power, gw_now_ms());
    gw_lights_init(&s_lights, gw_board_i2c());
    if (gw_lights_start(&s_lights)) ESP_LOGW(TAG, "lights board not found");
    nvs_start();
    sleep_if_flat();   // doesn't return if the cell is too flat to run on
    boot_record();
    ESP_LOGI(TAG, "POWER start %s (%s)", gw_power_state_name(s_power.state),
             ev == GW_PWR_EV_SHUTDOWN_STARTED ? "switch already off" : "ok");
    s_ident = gw_ident_load(s_ident_key);   // before anything starts the radio or WiFi

    xTaskCreate(power_task, "power", 4096, NULL, 6, NULL);
    xTaskCreate(ui_task, "ui", 3072, NULL, 5, NULL);
    xTaskCreate(telemetry_task, "telemetry", 4096, NULL, 4, NULL);
    xTaskCreate(rns_task, "rns", 16384, NULL, 3, NULL);

    if (s_power.state != GW_PWR_SHUTTING_DOWN) {
        gw_net_start();
        gw_sd_start();
#if CONFIG_GW_PROFILE_RELAY
        bool relay = true;
#else
        bool relay = false;
#endif
        uint32_t hold_ms = CONFIG_GW_WIFI_HOLD_S * 1000u;
        float miss_j = CONFIG_GW_WIFI_MISS_J;
#if CONFIG_GW_TEST_HOOKS
        if (test_options() & 0x02) {   // seconds, not minutes; and eager to save, so 10 s of quiet is enough
            relay = true;
            hold_ms = 5000;
            miss_j = 1;
        }
#endif
        if (relay) gw_wifi_manage(hold_ms, miss_j);
    }
}

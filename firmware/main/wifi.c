// wifi.c - the relay profile: the booth's WiFi sleeps until someone wants it.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
//
// gw_relay.h decides when; this feeds it, switches the access point, and keeps
// what it has learned in NVS. The gateway profile never starts it, and WiFi
// stays up.
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "freertos/task.h"
#include "nvs.h"
#include "gw_app.h"
#include "gw_relay.h"

static const char *TAG = "gw";
#define SAVE_EVERY_MS (6u * 3600u * 1000u)   // flash wears out; a lost evening of learning doesn't matter

static gw_relay_t s_relay;
static SemaphoreHandle_t s_lock;      // guards s_relay: this task, and whoever shuts the box down
static TaskHandle_t s_task;
static volatile unsigned s_offs;

static void load(void)
{
    gw_opt_state_t st;
    size_t n = sizeof st;
    nvs_handle_t h;
    if (nvs_open("gw", NVS_READONLY, &h) != ESP_OK) return;
    if (nvs_get_blob(h, "wifi_opt", &st, &n) == ESP_OK && n == sizeof st && gw_opt_load(&s_relay.opt, &st)) {
        unsigned gaps = 0;
        for (int c = 0; c < GW_OPT_CTX; c++) gaps += st.n[c];
        ESP_LOGI(TAG, "WIFI quiet spells learned from so far: %u", gaps);
    }
    nvs_close(h);
}

void gw_wifi_save(void)
{
    if (!s_task) return;
    gw_opt_state_t st;
    xSemaphoreTake(s_lock, portMAX_DELAY);
    bool due = s_relay.learned;
    s_relay.learned = false;
    if (due) gw_opt_save(&s_relay.opt, &st);
    xSemaphoreGive(s_lock);
    nvs_handle_t h;
    if (!due || nvs_open("gw", NVS_READWRITE, &h) != ESP_OK) return;
    if (nvs_set_blob(h, "wifi_opt", &st, sizeof st) != ESP_OK || nvs_commit(h) != ESP_OK)
        ESP_LOGW(TAG, "WIFI couldn't save what it learned");
    nvs_close(h);
}

static void wifi_task(void *arg)
{
    (void)arg;
    bool up = true;
    uint32_t saved = gw_now_ms();
    for (;;) {
        bool press = ulTaskNotifyTake(pdTRUE, pdMS_TO_TICKS(1000)) > 0;
        uint32_t now = gw_now_ms();
        gw_status_t st;
        gw_status_get(&st);
        bool low = st.have_ina && st.charge != GW_CHG_CHARGING && st.ina.vbus_v < GW_BATTERY_LOW_V;

        xSemaphoreTake(s_lock, portMAX_DELAY);
        // -1: the box has no clock yet
        bool want = gw_relay_feed(&s_relay, now, gw_net_used(), press, -1, low);
        uint32_t quiet_s = (now - s_relay.last) / 1000;
        bool preset = s_relay.choice.preset;
        xSemaphoreGive(s_lock);

        if (want != up) {
            up = want;
            if (!up) s_offs++;
            if (up) ESP_LOGI(TAG, "WIFI on");
            else ESP_LOGI(TAG, "WIFI off after %lu s quiet (%s)", (unsigned long)quiet_s, preset ? "preset" : "learned");
            gw_net_wifi(up);
        }
        if (now - saved > SAVE_EVERY_MS) {
            saved = now;
            gw_wifi_save();
        }
    }
}

void gw_wifi_manage(uint32_t hold_ms, float miss_j)
{
    // Assumed until the board is measured, as in sim/optim_eval.py
    gw_opt_costs_t costs = {.on_extra_w = 0.28f, .wake_j = 1.7f, .miss_j = miss_j, .low_batt_x = 3.0f};
    gw_relay_init(&s_relay, &costs, hold_ms, gw_now_ms());
    load();
    s_lock = xSemaphoreCreateMutex();
    ESP_LOGI(TAG, "WIFI relay profile: off when quiet, the button brings it back");
    xTaskCreate(wifi_task, "wifi", 4096, NULL, 4, &s_task);
}

void gw_wifi_press(void)
{
    if (s_task) xTaskNotifyGive(s_task);
}

bool gw_wifi_managed(unsigned *offs)
{
    *offs = s_offs;
    return s_task != NULL;
}

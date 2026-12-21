// ident.c - the box's Reticulum identity: made once, kept for good.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
//
// Its private key is 64 random bytes: an X25519 key, then an Ed25519 seed, the
// same layout Python RNS keeps in its identity files. Everyone who has a path
// through this box knows it by the hash of this key.
//
// It lives in a flash partition of its own ("ident", partitions.csv), because
// the settings partition gets erased when it can't be read, and that mustn't
// cost the box its identity. This one is never erased: if it can't be read, the
// box runs on a throwaway identity and says so, and the key may still be
// rescued from the flash.
//
// The key has to be made before the radio starts. The chip's random numbers
// are only truly random while WiFi runs or while the bootloader's entropy source
// is on, and that source must be off again before anything uses the radio
// (bootloader_random.h). So main.c asks for the key before it starts anything.
#include <string.h>
#include "bootloader_random.h"
#include "esp_log.h"
#include "esp_random.h"
#include "nvs.h"
#include "nvs_flash.h"
#include "gw_app.h"

#define PARTITION "ident"

static const char *TAG = "gw";

static void make_key(uint8_t key[GW_IDENT_KEY])
{
#if !CONFIG_GW_SIM   // QEMU has no such source
    bootloader_random_enable();
#endif
    esp_fill_random(key, GW_IDENT_KEY);
#if !CONFIG_GW_SIM
    bootloader_random_disable();
#endif
    // Clamp the X25519 half as RFC 7748 does, so every implementation that
    // loads this key gets the same public key from it.
    key[0] &= 0xF8;
    key[31] = (uint8_t)((key[31] & 0x7F) | 0x40);
}

gw_ident_t gw_ident_load(uint8_t key[GW_IDENT_KEY])
{
    nvs_handle_t h;
    esp_err_t err = nvs_flash_init_partition(PARTITION);
    if (!err) err = nvs_open_from_partition(PARTITION, "rns", NVS_READWRITE, &h);
    if (err) {
        ESP_LOGE(TAG, "IDENT unreadable (%s): left alone, using a temporary identity", esp_err_to_name(err));
        make_key(key);
        return GW_IDENT_TEMPORARY;
    }
    gw_ident_t got = GW_IDENT_STORED;
    size_t len = GW_IDENT_KEY;
    err = nvs_get_blob(h, "transport_id", key, &len);
    if (err == ESP_ERR_NVS_NOT_FOUND) {
        make_key(key);
        err = nvs_set_blob(h, "transport_id", key, GW_IDENT_KEY);
        if (!err) err = nvs_commit(h);
        got = err ? GW_IDENT_TEMPORARY : GW_IDENT_NEW;
        if (err) ESP_LOGE(TAG, "IDENT not saved: %s", esp_err_to_name(err));
    } else if (err || len != GW_IDENT_KEY) {
        ESP_LOGE(TAG, "IDENT damaged (%s): left alone, using a temporary identity", esp_err_to_name(err));
        make_key(key);
        got = GW_IDENT_TEMPORARY;
    }
    nvs_close(h);
    return got;
}

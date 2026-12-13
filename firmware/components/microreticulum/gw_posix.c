// gw_posix.c - POSIX calls microReticulum expects that ESP-IDF doesn't provide.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
//
// Outside Arduino, microReticulum's OS::sleep() calls nanosleep(). ESP-IDF
// v6.1.1's C library declares it but nothing implements it for the chip, so
// the first build that pulled in Transport::start failed to link. Providing it
// here leaves the upstream sources untouched.
#include <errno.h>
#include <time.h>
#include "esp_rom_sys.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

int nanosleep(const struct timespec *req, struct timespec *rem)
{
    if (!req || req->tv_nsec < 0 || req->tv_nsec >= 1000000000L || req->tv_sec < 0) {
        errno = EINVAL;
        return -1;
    }
    uint64_t us = (uint64_t)req->tv_sec * 1000000u + (uint64_t)req->tv_nsec / 1000u;
    // Whole ticks go to the scheduler, so other tasks (and the idle task the
    // watchdog checks) run meanwhile; only the remainder busy-waits
    uint64_t tick_us = 1000000u / configTICK_RATE_HZ;
    if (us >= tick_us) {
        vTaskDelay((TickType_t)(us / tick_us));
        us %= tick_us;
    }
    if (us) esp_rom_delay_us((uint32_t)us);
    if (rem) rem->tv_sec = rem->tv_nsec = 0;
    return 0;
}

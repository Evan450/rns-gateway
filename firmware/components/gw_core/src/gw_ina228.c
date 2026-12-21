// gw_ina228.c - INA228 power monitor.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
#include "gw_ina228.h"

static int rd(const gw_ina228_t *m, uint8_t reg, uint8_t *buf, size_t n)
{
    return gw_i2c_xfer(m->bus, GW_INA228_ADDR, &reg, 1, buf, n);
}

static int rd16(const gw_ina228_t *m, uint8_t reg, uint16_t *v)
{
    uint8_t b[2];
    int err = rd(m, reg, b, 2);
    if (!err) *v = (uint16_t)(b[0] << 8 | b[1]);
    return err;
}

static int wr16(const gw_ina228_t *m, uint8_t reg, uint16_t v)
{
    uint8_t w[3] = {reg, (uint8_t)(v >> 8), (uint8_t)v};
    return gw_i2c_xfer(m->bus, GW_INA228_ADDR, w, 3, NULL, 0);
}

// A 20-bit two's complement value in bits 23..4 of a 3-byte register.
static int32_t s20(const uint8_t b[3])
{
    int32_t v = (int32_t)((uint32_t)b[0] << 16 | (uint32_t)b[1] << 8 | b[2]) >> 4;
    if (v & 0x80000) v -= 0x100000;
    return v;
}

static uint64_t u40(const uint8_t b[5])
{
    uint64_t v = 0;
    for (int i = 0; i < 5; i++) v = v << 8 | b[i];
    return v;
}

int gw_ina228_start(gw_ina228_t *m, const gw_i2c_t *bus, float r_shunt_ohm, float max_current_a)
{
    *m = (gw_ina228_t){0};
    m->bus = bus;
    m->r_shunt = r_shunt_ohm;
    m->current_lsb = max_current_a / 524288.0f;   // 2^19
    float cal = 13107.2e6f * m->current_lsb * r_shunt_ohm;
    if (cal < 1.0f || cal > 32767.0f) return GW_ERR_BAD;   // SHUNT_CAL is 15 bits
    m->shunt_cal = (uint16_t)(cal + 0.5f);

    uint16_t mfr, dev;
    int err = rd16(m, INA228_MANUFACTURER_ID, &mfr);
    if (!err) err = rd16(m, INA228_DEVICE_ID, &dev);
    if (err) return err;
    if (mfr != 0x5449 || (dev >> 4) != 0x228) return GW_ERR_BAD;   // "TI", die 0x228

    err = wr16(m, INA228_CONFIG, 0x0000);   // ADCRANGE 0: +-163.84 mV, room for 0.5 A x 0.1 ohm
    if (!err) err = wr16(m, INA228_ADC_CONFIG, GW_INA228_ADC_CONFIG);
    if (!err) err = wr16(m, INA228_SHUNT_CAL, m->shunt_cal);
    uint16_t back;
    if (!err) err = rd16(m, INA228_SHUNT_CAL, &back);
    if (!err && (back & 0x7FFF) != m->shunt_cal) err = GW_ERR_BAD;
    m->ready = (err == GW_OK);
    return err;
}

int gw_ina228_fresh(gw_ina228_t *m, bool *yes)
{
    if (!m->ready) return GW_ERR_IO;
    uint16_t v;
    int err = rd16(m, INA228_DIAG_ALRT, &v);
    // CNVRF. Reading it here clears it, and so did gw_ina228_start()'s write to ADC_CONFIG.
    if (!err) *yes = (v & 0x0002) != 0;
    return err;
}

int gw_ina228_shutdown(gw_ina228_t *m)
{
    m->ready = false;
    return wr16(m, INA228_ADC_CONFIG, GW_INA228_ADC_CONFIG & 0x0FFF);   // MODE 0
}

int gw_ina228_read(gw_ina228_t *m, gw_ina228_reading_t *out)
{
    if (!m->ready) return GW_ERR_IO;
    uint8_t vs[3], vb[3], cu[3], pw[3], en[5], ch[5], dt[2];
    int err = rd(m, INA228_VSHUNT, vs, 3);
    if (!err) err = rd(m, INA228_VBUS, vb, 3);
    if (!err) err = rd(m, INA228_CURRENT, cu, 3);
    if (!err) err = rd(m, INA228_POWER, pw, 3);
    if (!err) err = rd(m, INA228_ENERGY, en, 5);
    if (!err) err = rd(m, INA228_CHARGE, ch, 5);
    if (!err) err = rd(m, INA228_DIETEMP, dt, 2);
    if (err) return err;

    out->vshunt_v = (float)s20(vs) * 312.5e-9f;
    out->vbus_v = (float)s20(vb) * 195.3125e-6f;
    out->current_a = (float)s20(cu) * m->current_lsb;
    uint32_t p = (uint32_t)pw[0] << 16 | (uint32_t)pw[1] << 8 | pw[2];
    out->power_w = 3.2f * m->current_lsb * (float)p;
    out->energy_j = 16.0f * 3.2f * m->current_lsb * (float)u40(en);
    uint64_t c = u40(ch);
    int64_t cs = (c & 0x8000000000ULL) ? (int64_t)c - (int64_t)0x10000000000LL : (int64_t)c;
    out->charge_c = m->current_lsb * (float)cs;
    out->die_c = (float)(int16_t)(dt[0] << 8 | dt[1]) * 7.8125e-3f;
    return GW_OK;
}

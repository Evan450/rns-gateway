// gw_lora.c - the LoRa modem: SX1262 commands, RNode framing, listen before talk.
// Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
#include "gw_lora.h"
#include <math.h>
#include <string.h>

// SX1261/2 commands (datasheet section 13)
enum {
    OP_SLEEP = 0x84, OP_STANDBY = 0x80, OP_TX = 0x83, OP_RX = 0x82, OP_RF_FREQ = 0x86,
    OP_PACKET_TYPE = 0x8A, OP_MODULATION = 0x8B, OP_PACKET_PARAMS = 0x8C, OP_TX_PARAMS = 0x8E,
    OP_BUFFER_BASE = 0x8F, OP_DIO_IRQ = 0x08, OP_CLEAR_IRQ = 0x02, OP_GET_IRQ = 0x12,
    OP_RX_BUFFER_STATUS = 0x13, OP_PACKET_STATUS = 0x14, OP_WRITE_REG = 0x0D, OP_READ_REG = 0x1D,
    OP_WRITE_BUF = 0x0E, OP_READ_BUF = 0x1E, OP_CALIBRATE = 0x89, OP_CALIBRATE_IMAGE = 0x98,
    OP_REGULATOR = 0x96, OP_DIO2_RF = 0x9D, OP_DIO3_TCXO = 0x97, OP_PA_CONFIG = 0x95,
    OP_CLEAR_ERRORS = 0x07,
};
enum {
    REG_SYNC_MSB = 0x0740, REG_SYNC_LSB = 0x0741, REG_IQ = 0x0736, REG_SENS = 0x0889,
    REG_TX_CLAMP = 0x08D8, REG_OCP = 0x08E7, REG_LNA = 0x08AC,
};
enum {
    IRQ_TX_DONE = 0x0001, IRQ_RX_DONE = 0x0002, IRQ_PREAMBLE = 0x0004, IRQ_HEADER_VALID = 0x0010,
    IRQ_HEADER_ERR = 0x0020, IRQ_CRC_ERR = 0x0040, IRQ_TIMEOUT = 0x0200,
};
#define IRQ_ALL (IRQ_TX_DONE | IRQ_RX_DONE | IRQ_PREAMBLE | IRQ_HEADER_VALID | IRQ_HEADER_ERR | IRQ_CRC_ERR | IRQ_TIMEOUT)

// ---- figures RNode derives from the settings (rnode_util.h updateBitrate) ----

static float symbol_ms(const gw_lora_cfg_t *c) { return (float)(1u << c->sf) / (float)c->bw_hz * 1000.0f; }

uint32_t gw_lora_bitrate(const gw_lora_cfg_t *c)
{
    return (uint32_t)(c->sf * ((4.0 / c->cr) / ((double)(1u << c->sf) / (c->bw_hz / 1000.0))) * 1000.0);
}

static bool fast(const gw_lora_cfg_t *c) { return gw_lora_bitrate(c) > 30000; }

uint16_t gw_lora_preamble(const gw_lora_cfg_t *c)
{
    float target = 24.0f - (fast(c) ? 18.0f : 0.0f);   // LORA_PREAMBLE_TARGET_MS, _FAST_DELTA
    float sym = target / symbol_ms(c);
    return sym < 18.0f ? 18 : (uint16_t)ceilf(sym);    // LORA_PREAMBLE_SYMBOLS_MIN
}

static bool ldro(const gw_lora_cfg_t *c) { return (long)((1u << c->sf) / (c->bw_hz / 1000.0)) > 16; }

uint32_t gw_lora_airtime_ms(const gw_lora_cfg_t *c, uint16_t preamble, size_t len)
{
    // Semtech's LoRa time-on-air (explicit header, CRC on). The SX126x counts
    // SF5/6 slightly differently; this is only used for timeouts and holds.
    double ts = symbol_ms(c);
    int de = ldro(c) ? 1 : 0;
    double num = 8.0 * len - 4.0 * c->sf + 28 + 16;
    double den = 4.0 * (c->sf - 2 * de);
    double n = ceil(num / den) * c->cr;
    if (n < 0) n = 0;
    return (uint32_t)ceil((preamble + 4.25) * ts + (8 + n) * ts);
}

// ---- the chip -----------------------------------------------------------

static int xfer(gw_lora_t *m, const uint8_t *w, uint8_t *r, size_t n)
{
    const gw_radio_bus_t *b = m->bus;
    if (b->wait_ready(b->ctx, 50) != 0) return -1;
    int err = b->xfer(b->ctx, w, r, n);
    if (err) m->stats.chip_errors++;
    return err;
}

static int cmd(gw_lora_t *m, uint8_t op, const uint8_t *p, size_t n)
{
    uint8_t w[GW_RNODE_FRAME + 4], r[sizeof w];
    w[0] = op;
    if (n) memcpy(w + 1, p, n);
    return xfer(m, w, r, n + 1);
}

static int cmd1(gw_lora_t *m, uint8_t op, uint8_t v) { return cmd(m, op, &v, 1); }

static int get(gw_lora_t *m, uint8_t op, uint8_t *out, size_t n)   // status byte, then n bytes
{
    uint8_t w[8] = {op}, r[8];
    int err = xfer(m, w, r, n + 2);
    if (!err) memcpy(out, r + 2, n);
    return err;
}

static int write_reg(gw_lora_t *m, uint16_t a, uint8_t v)
{
    uint8_t p[3] = {(uint8_t)(a >> 8), (uint8_t)a, v};
    return cmd(m, OP_WRITE_REG, p, 3);
}

static int read_reg(gw_lora_t *m, uint16_t a, uint8_t *v)
{
    uint8_t w[5] = {OP_READ_REG, (uint8_t)(a >> 8), (uint8_t)a, 0, 0}, r[5];
    int err = xfer(m, w, r, 5);
    if (!err) *v = r[4];
    return err;
}

static int modify_reg(gw_lora_t *m, uint16_t a, uint8_t clear, uint8_t set)
{
    uint8_t v;
    int err = read_reg(m, a, &v);
    return err ? err : write_reg(m, a, (uint8_t)((v & ~clear) | set));
}

static uint8_t bw_code(uint32_t bw)   // RNode's setSignalBandwidth: round up to the chip's next
{
    static const struct { uint32_t hz; uint8_t code; } t[] = {
        {7800, 0x00}, {10400, 0x08}, {15600, 0x01}, {20800, 0x09}, {31250, 0x02},
        {41700, 0x0A}, {62500, 0x03}, {125000, 0x04}, {250000, 0x05},
    };
    for (size_t i = 0; i < sizeof t / sizeof t[0]; i++)
        if (bw <= t[i].hz) return t[i].code;
    return 0x06;   // 500 kHz
}

static int packet_params(gw_lora_t *m, uint8_t len)
{
    uint16_t pre = m->peeking ? GW_MESHT_PREAMBLE : m->preamble;
    uint8_t p[6] = {(uint8_t)(pre >> 8), (uint8_t)pre, 0x00 /* explicit header */,
                    len, 0x01 /* CRC on */, 0x00 /* standard IQ */};
    int err = cmd(m, OP_PACKET_PARAMS, p, 6);
    // Errata 15.4: SetPacketParams resets bit 2 of 0x0736 to a value that
    // breaks standard-IQ reception; it must be set again after every call.
    return err ? err : modify_reg(m, REG_IQ, 0, 0x04);
}

static int listen(gw_lora_t *m)
{
    const gw_radio_bus_t *b = m->bus;
    int err = cmd1(m, OP_STANDBY, 0);
    if (!err) err = packet_params(m, 255);
    b->rf_mode(b->ctx, GW_RF_RX);
    uint8_t forever[3] = {0xFF, 0xFF, 0xFF};   // continuous receive
    if (!err) err = cmd(m, OP_RX, forever, 3);
    m->state = GW_LORA_RX;
    return err;
}

static int send_frame(gw_lora_t *m, uint32_t now)
{
    const gw_radio_bus_t *b = m->bus;
    uint8_t w[GW_RNODE_FRAME + 2];
    size_t n = m->flen[m->cur];
    int err = cmd1(m, OP_STANDBY, 0);
    w[0] = 0;   // buffer offset: the TX base address
    memcpy(w + 1, m->frames[m->cur], n);
    if (!err) err = cmd(m, OP_WRITE_BUF, w, n + 1);
    if (!err) err = packet_params(m, (uint8_t)n);
    b->rf_mode(b->ctx, GW_RF_TX);
    uint8_t no_timeout[3] = {0, 0, 0};
    if (!err) err = cmd(m, OP_TX, no_timeout, 3);
    m->state = GW_LORA_TX;
    m->tx_started = now;
    m->tx_limit_ms = 2 * gw_lora_airtime_ms(&m->cfg, m->preamble, n) + 1000;
    return err;
}

static uint32_t rnd(gw_lora_t *m)   // xorshift32
{
    uint32_t x = m->rand;
    x ^= x << 13;
    x ^= x >> 17;
    x ^= x << 5;
    return m->rand = x;
}

int gw_lora_start(gw_lora_t *m, const gw_radio_bus_t *bus, const gw_lora_cfg_t *cfg, uint32_t seed, uint32_t now)
{
    memset(m, 0, sizeof *m);
    m->bus = bus;
    m->cfg = *cfg;
    m->rand = seed ? seed : 0x2545F491u;
    m->bitrate = gw_lora_bitrate(cfg);
    m->preamble = gw_lora_preamble(cfg);
    m->symbol_ms = symbol_ms(cfg);
    float slot = m->symbol_ms * 12;                               // CSMA_SLOT_SYMBOLS
    if (slot > 100) slot = 100;                                   // CSMA_SLOT_MAX_MS
    if (slot < 24) slot = fast(cfg) ? 6 : 24;                     // CSMA_SLOT_MIN_MS (- FAST_DELTA)
    m->slot_ms = (uint32_t)slot;
    m->difs_ms = 2 * m->slot_ms;
    gw_rnode_rx_init(&m->rx);
    m->state = GW_LORA_OFF;
    if (cfg->sf < 5 || cfg->sf > 12 || cfg->cr < 5 || cfg->cr > 8 || !cfg->freq_hz) return GW_ERR_BAD;

    bus->reset(bus->ctx);
    if (bus->wait_ready(bus->ctx, 100)) return GW_ERR_IO;
    // An SX126x powers up with the LoRa sync word in these registers; RNode
    // checks it the same way before trusting the chip.
    uint8_t hi = 0, lo = 0;
    if (read_reg(m, REG_SYNC_MSB, &hi) || read_reg(m, REG_SYNC_LSB, &lo)) return GW_ERR_IO;
    uint16_t sync = (uint16_t)(hi << 8 | lo);
    if (sync != 0x1424 && sync != 0x4434) return GW_ERR_NACK;

    int err = cmd1(m, OP_STANDBY, 0);
    if (!err && cfg->tcxo) {
        uint8_t p[4] = {0x02, 0x00, 0x01, 0x40};   // 1.8 V, 5 ms start-up (320 x 15.625 us)
        err = cmd(m, OP_DIO3_TCXO, p, 4);
    }
    if (!err) err = cmd1(m, OP_REGULATOR, 0x01);           // DC-DC
    if (!err) err = cmd1(m, OP_CALIBRATE, 0x7F);           // everything, now the clock is running
    if (!err) err = bus->wait_ready(bus->ctx, 50);
    if (!err) {
        uint8_t band[2];
        uint32_t f = cfg->freq_hz;
        if (f >= 902000000) { band[0] = 0xE1; band[1] = 0xE9; }
        else if (f >= 863000000) { band[0] = 0xD7; band[1] = 0xDB; }
        else if (f >= 779000000) { band[0] = 0xC1; band[1] = 0xC5; }
        else if (f >= 470000000) { band[0] = 0x75; band[1] = 0x81; }
        else { band[0] = 0x6B; band[1] = 0x6F; }
        err = cmd(m, OP_CALIBRATE_IMAGE, band, 2);
    }
    if (!err) err = bus->wait_ready(bus->ctx, 50);
    uint8_t zero2[2] = {0, 0};
    if (!err) err = cmd(m, OP_CLEAR_ERRORS, zero2, 2);     // the TCXO's start-up error, if any
    if (!err) err = cmd1(m, OP_PACKET_TYPE, 0x01);         // LoRa
    if (!err) err = cmd1(m, OP_STANDBY, 0);
    if (!err) err = write_reg(m, REG_SYNC_MSB, 0x14);      // what RNode writes, whatever it's asked
    if (!err) err = write_reg(m, REG_SYNC_LSB, 0x24);
    if (!err && cfg->dio2_rf_switch) err = cmd1(m, OP_DIO2_RF, 0x01);
    if (!err) {
        uint32_t frf = (uint32_t)(((uint64_t)cfg->freq_hz << 25) / 32000000u);
        uint8_t p[4] = {(uint8_t)(frf >> 24), (uint8_t)(frf >> 16), (uint8_t)(frf >> 8), (uint8_t)frf};
        err = cmd(m, OP_RF_FREQ, p, 4);
    }
    if (!err) {
        uint8_t pa[4] = {0x04, 0x07, 0x00, 0x01};          // SX1262, up to +22 dBm
        err = cmd(m, OP_PA_CONFIG, pa, 4);
    }
    if (!err) err = modify_reg(m, REG_TX_CLAMP, 0, 0x1E); // errata 15.2: antenna mismatch
    if (!err) err = write_reg(m, REG_OCP, 0x38);          // 140 mA, the datasheet's SX1262 value
    if (!err) {
        int p = cfg->tx_dbm > 22 ? 22 : cfg->tx_dbm < -9 ? -9 : cfg->tx_dbm;
        uint8_t tx[2] = {(uint8_t)(int8_t)p, 0x02};        // 40 us ramp, as RNode
        err = cmd(m, OP_TX_PARAMS, tx, 2);
    }
    if (!err) err = write_reg(m, REG_LNA, 0x96);          // LNA boost, as RNode
    if (!err) err = cmd(m, OP_BUFFER_BASE, zero2, 2);
    if (!err) {
        uint8_t mod[4] = {cfg->sf, bw_code(cfg->bw_hz), (uint8_t)(cfg->cr - 4), ldro(cfg) ? 1 : 0};
        err = cmd(m, OP_MODULATION, mod, 4);
    }
    if (!err) err = bw_code(cfg->bw_hz) == 0x06 ? modify_reg(m, REG_SENS, 0x04, 0)    // errata 15.1
                                                : modify_reg(m, REG_SENS, 0, 0x04);
    if (!err) {
        uint8_t irq[8] = {IRQ_ALL >> 8, IRQ_ALL & 0xFF, IRQ_ALL >> 8, IRQ_ALL & 0xFF, 0, 0, 0, 0};
        err = cmd(m, OP_DIO_IRQ, irq, 8);
    }
    if (!err) err = listen(m);
    if (err) {
        m->state = GW_LORA_OFF;
        bus->rf_mode(bus->ctx, GW_RF_OFF);
        return GW_ERR_IO;
    }
    m->hold_until = now;
    return GW_OK;
}

static void hold(gw_lora_t *m, uint32_t now, uint32_t base);

// Retune for the visit or back again: sync word, frequency, modulation, and the
// 500 kHz errata bit, all from standby. Everything else start() set stays.
static int tune(gw_lora_t *m, uint32_t freq, uint32_t bw, uint8_t sf, uint8_t cr, bool ldro_on, uint8_t s_hi, uint8_t s_lo)
{
    int err = cmd1(m, OP_STANDBY, 0);
    if (!err) err = write_reg(m, REG_SYNC_MSB, s_hi);
    if (!err) err = write_reg(m, REG_SYNC_LSB, s_lo);
    if (!err) {
        uint32_t frf = (uint32_t)(((uint64_t)freq << 25) / 32000000u);
        uint8_t p[4] = {(uint8_t)(frf >> 24), (uint8_t)(frf >> 16), (uint8_t)(frf >> 8), (uint8_t)frf};
        err = cmd(m, OP_RF_FREQ, p, 4);
    }
    if (!err) {
        uint8_t mod[4] = {sf, bw_code(bw), (uint8_t)(cr - 4), ldro_on ? 1 : 0};
        err = cmd(m, OP_MODULATION, mod, 4);
    }
    if (!err) err = bw_code(bw) == 0x06 ? modify_reg(m, REG_SENS, 0x04, 0) : modify_reg(m, REG_SENS, 0, 0x04);
    return err;
}

void gw_lora_peek(gw_lora_t *m, const gw_lora_peek_t *p, gw_mesht_t *mt, uint32_t now)
{
    m->peek = *p;
    m->mt = (p->window_ms && p->freq_hz && p->sf >= 5 && p->sf <= 12 && p->cr >= 5 && p->cr <= 8) ? mt : NULL;
    m->peeking = false;
    m->peek_at = now + (p->every_ms < 60000 ? p->every_ms : 60000);
}

static void peek_start(gw_lora_t *m, uint32_t now)
{
    const gw_lora_peek_t *p = &m->peek;
    m->peeking = true;
    m->busy_air = false;
    // Meshtastic sets the low-data-rate flag when a symbol lasts 16 ms or more
    bool ldro_on = (1000.0 * (1u << p->sf)) / p->bw_hz >= 16.0;
    if (tune(m, p->freq_hz, p->bw_hz, p->sf, p->cr, ldro_on, GW_MESHT_SYNC_MSB, GW_MESHT_SYNC_LSB) || listen(m)) {
        m->stats.chip_errors++;
    }
    m->peek_end = now + p->window_ms;
}

static void peek_end(gw_lora_t *m, uint32_t now)
{
    const gw_lora_cfg_t *c = &m->cfg;
    m->peeking = false;
    m->mt->windows++;
    m->mt->listened_ms += now - (m->peek_end - m->peek.window_ms);
    if (tune(m, c->freq_hz, c->bw_hz, c->sf, c->cr, ldro(c), 0x14, 0x24) || listen(m)) m->stats.chip_errors++;
    m->peek_at = now + m->peek.every_ms;
    hold(m, now, m->difs_ms);   // listen a while before talking: traffic went on without us
}

void gw_lora_stop(gw_lora_t *m)
{
    if (m->state == GW_LORA_OFF) return;
    cmd1(m, OP_SLEEP, 0x00);
    m->bus->rf_mode(m->bus->ctx, GW_RF_OFF);
    m->state = GW_LORA_OFF;
}

int gw_lora_park(const gw_radio_bus_t *bus)
{
    uint8_t w[2] = {OP_SLEEP, 0x00}, r[2];
    bus->reset(bus->ctx);
    int err = bus->wait_ready(bus->ctx, 100) ? GW_ERR_IO : bus->xfer(bus->ctx, w, r, sizeof w);
    bus->rf_mode(bus->ctx, GW_RF_OFF);
    return err;
}

bool gw_lora_send(gw_lora_t *m, const uint8_t *pkt, size_t len)
{
    if (m->state == GW_LORA_OFF || len == 0 || len > GW_RNODE_MTU || m->qcount == GW_LORA_QUEUE) {
        m->stats.tx_dropped++;
        return false;
    }
    unsigned i = (m->qhead + m->qcount) % GW_LORA_QUEUE;
    memcpy(m->q[i], pkt, len);
    m->qlen[i] = (uint16_t)len;
    m->qcount++;
    return true;
}

static void pop(gw_lora_t *m)
{
    m->qhead = (m->qhead + 1) % GW_LORA_QUEUE;
    m->qcount--;
}

static void hold(gw_lora_t *m, uint32_t now, uint32_t base)
{
    // RNode's CSMA, simplified: wait out the gap, then a random number of slots
    uint32_t until = now + base + (rnd(m) % 4) * m->slot_ms;
    if ((int32_t)(until - m->hold_until) > 0) m->hold_until = until;
}

// Read the frame that just arrived into buf (GW_RNODE_FRAME bytes), with its signal.
static size_t read_frame(gw_lora_t *m, uint8_t *buf, int *rssi, int *snr_x4)
{
    uint8_t st[2], ps[3];
    if (get(m, OP_RX_BUFFER_STATUS, st, 2) || st[0] == 0) return 0;
    uint8_t w[GW_RNODE_FRAME + 3] = {OP_READ_BUF, st[1], 0}, r[sizeof w];
    if (xfer(m, w, r, (size_t)st[0] + 3)) return 0;
    memcpy(buf, r + 3, st[0]);
    *rssi = 0;
    *snr_x4 = 0;
    if (get(m, OP_PACKET_STATUS, ps, 3) == 0) {
        *rssi = -(int)ps[0] / 2;
        *snr_x4 = (int8_t)ps[1];
    }
    return st[0];
}

size_t gw_lora_poll(gw_lora_t *m, uint32_t now, uint8_t *out)
{
    if (m->state == GW_LORA_OFF) return 0;
    const gw_radio_bus_t *b = m->bus;
    uint16_t irq = 0;
    if (!b->irq || b->irq(b->ctx)) {
        uint8_t v[2];
        if (get(m, OP_GET_IRQ, v, 2) == 0) {
            irq = (uint16_t)(v[0] << 8 | v[1]);
            if (irq) cmd(m, OP_CLEAR_IRQ, v, 2);
        }
    }

    if (m->state == GW_LORA_TX) {
        if (irq & IRQ_TX_DONE) {
            m->stats.tx_frames++;
            if (++m->cur < m->nframes) {
                send_frame(m, now);
                return 0;
            }
            m->stats.tx_packets++;
            pop(m);
            listen(m);
            hold(m, now, 3 * m->slot_ms);   // CSMA_POST_TX_YIELD_SLOTS: let others answer
        } else if (now - m->tx_started > m->tx_limit_ms) {
            m->stats.tx_timeouts++;
            pop(m);
            listen(m);
        }
        return 0;
    }

    if (m->peeking) {
        // on the visit: note what Meshtastic sends, keep nothing, answer nothing
        if ((irq & IRQ_RX_DONE) && (irq & IRQ_CRC_ERR)) {
            m->mt->crc_errors++;
        } else if (irq & IRQ_RX_DONE) {
            uint8_t f[GW_RNODE_FRAME];
            int rssi, snr;
            size_t n = read_frame(m, f, &rssi, &snr);
            if (n) gw_mesht_frame(m->mt, f, n, rssi, snr, now);
        }
        if ((int32_t)(now - m->peek_end) >= 0) peek_end(m, now);
        return 0;
    }

    size_t got = 0;
    if (irq & (IRQ_PREAMBLE | IRQ_HEADER_VALID)) {
        m->busy_air = true;
        m->air_seen = now;
    }
    if (irq & (IRQ_RX_DONE | IRQ_HEADER_ERR | IRQ_TIMEOUT)) {
        m->busy_air = false;
        hold(m, now, m->difs_ms);
    }
    if ((irq & IRQ_RX_DONE) && (irq & IRQ_CRC_ERR)) {
        m->stats.rx_crc_errors++;
    } else if (irq & IRQ_RX_DONE) {
        uint8_t f[GW_RNODE_FRAME];
        int rssi, snr;
        size_t n = read_frame(m, f, &rssi, &snr);
        if (n) {
            m->stats.rx_frames++;
            m->stats.last_rssi = rssi;
            m->stats.last_snr_x4 = snr;
            got = gw_rnode_rx(&m->rx, f, n, out);
            if (got) m->stats.rx_packets++;
        }
    }
    // A preamble that never became a frame stops counting as traffic after
    // as long as the longest frame would take.
    if (m->busy_air && now - m->air_seen > gw_lora_airtime_ms(&m->cfg, m->preamble, GW_RNODE_FRAME))
        m->busy_air = false;

    // Time to visit the other channel: when the air is quiet and nothing is waiting
    // to go out, or a whole period late if Reticulum never stops talking.
    if (m->mt && !got && !m->busy_air && (int32_t)(now - m->peek_at) >= 0 &&
        (m->qcount == 0 || now - m->peek_at > m->peek.every_ms)) {
        peek_start(m, now);
        return 0;
    }

    if (!got && !m->busy_air && m->qcount && (int32_t)(now - m->hold_until) >= 0) {
        unsigned i = m->qhead;
        uint8_t header = (uint8_t)(rnd(m) & 0xF0);   // RNode: random(256) & 0xF0
        m->nframes = gw_rnode_split(m->q[i], m->qlen[i], header, m->frames, m->flen);
        m->cur = 0;
        if (m->nframes == 0) {
            pop(m);
            m->stats.tx_dropped++;
        } else {
            send_frame(m, now);
        }
    }
    return got;
}

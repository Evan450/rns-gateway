# radio.py - an SX1262 at command level, the air between radios, an RNode-like peer and a Meshtastic node.
# Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
"""Written from Semtech's SX1261/2 datasheet (DS_SX1261-2 v2.1), the parts the
firmware uses: the SPI command set, registers, the data buffer, IRQ flags and
DIO1, the chip's modes, and time on air. It does not model RF: two radios
hear each other when they share frequency, spreading factor, bandwidth, low
data rate optimisation and sync word, and they are both listening at the
right time. Two frames that overlap at a receiver arrive as a CRC error.

It does model the trap RNode documents (errata 15.4): SetPacketParams clears
bit 2 of register 0x0736, and a receiver with that bit clear hears nothing
while its transmitter still works. Firmware that forgets the fix fails here
as it would on the air.

The clock is the board's (time.monotonic in the emulator, a fake one in the
host tests), and everything advances lazily whenever the radio is touched."""
from __future__ import annotations

import math
import struct
import random

STBY_RC, STBY_XOSC, FS, RX, TX, SLEEP = 2, 3, 4, 5, 6, 0
IRQ_TX_DONE, IRQ_RX_DONE, IRQ_PREAMBLE, IRQ_HEADER_VALID = 0x01, 0x02, 0x04, 0x10
IRQ_CRC_ERR, IRQ_TIMEOUT = 0x40, 0x200
BW_HZ = {0x00: 7800, 0x08: 10400, 0x01: 15600, 0x09: 20800, 0x02: 31250, 0x0A: 41700,
         0x03: 62500, 0x04: 125000, 0x05: 250000, 0x06: 500000}
REG_DEFAULTS = {0x0740: 0x14, 0x0741: 0x24, 0x0736: 0x0D, 0x0889: 0x04, 0x08D8: 0xC8,
                0x08E7: 0x18, 0x08AC: 0x94}


def ldro_needed(sf: int, bw_hz: int) -> bool:
    return (1 << sf) / (bw_hz / 1000) > 16


def airtime(sf: int, bw_hz: int, cr: int, preamble: int, length: int, ldro: bool) -> float:
    """Seconds on air: Semtech's formula, explicit header, CRC on. cr is 5..8."""
    ts = (1 << sf) / bw_hz
    n = math.ceil((8 * length - 4 * sf + 28 + 16) / (4 * (sf - 2 * int(ldro)))) * cr
    return (preamble + 4.25) * ts + (8 + max(n, 0)) * ts


class Tx:
    def __init__(self, sender, frame: bytes, key: tuple, start: float, end: float, preamble_s: float, symbol_s: float):
        self.sender, self.frame, self.key = sender, frame, key
        self.start, self.end, self.preamble_end = start, end, start + preamble_s
        # A receiver notices a preamble a few symbols in, long before it ends.
        # 8 symbols is this model's assumption, not a datasheet figure.
        self.detect_at = start + min(8 * symbol_s, preamble_s)


class Air:
    """Every frame sent, kept for a minute so each radio can work out what it heard."""
    def __init__(self, clock):
        self.clock = clock
        self.txs: list[Tx] = []

    def send(self, tx: Tx) -> None:
        now = self.clock()
        self.txs = [t for t in self.txs if t.end > now - 60] + [tx]

    def heard_by(self, listener, key: tuple, since: float, now: float, seen: set):
        """Frames for `listener` that ended by now, oldest first: (tx, collided)."""
        out = []
        for t in self.txs:
            if t.sender is listener or id(t) in seen or t.key != key or t.end > now or t.preamble_end < since:
                continue
            collided = any(o is not t and o.sender is not listener and o.key == key
                           and o.start < t.end and t.start < o.end for o in self.txs)
            out.append((t, collided))
        return out

    def busy_for(self, listener, key: tuple, now: float) -> bool:
        return any(t.sender is not listener and t.key == key and t.detect_at <= now < t.end for t in self.txs)


class SX1262:
    def __init__(self, air: Air, clock):
        self.air, self.clock = air, clock
        self.fe_mode = 0                 # what the board's front end is set to (0 off, 1 RX, 2 TX)
        self.errors: list[str] = []      # anything a real chip would reject or a test should know
        self.sent: list[dict] = []       # every frame transmitted, with the settings it went with
        self.power_off()

    # --- state ---------------------------------------------------------------
    def power_off(self) -> None:
        self.mode = SLEEP
        self.powered = False

    def reset(self) -> None:
        self.powered = True
        self.mode = STBY_RC
        self.regs = dict(REG_DEFAULTS)
        self.buf = bytearray(256)
        self.packet_type = 0
        self.freq_hz = 0
        self.sf, self.bw, self.cr, self.ldro = 7, 0x04, 1, 0
        self.preamble, self.implicit, self.payload_len, self.crc, self.iq_inverted = 8, 0, 255, 1, 0
        self.tx_power = 0
        self.tx_base = self.rx_base = 0
        self.irq = 0
        self.irq_mask = self.dio1_mask = 0
        self.tx_end = 0.0
        self.rx_continuous = False
        self.rx_since = 0.0
        self.seen: set = set()
        self.rx_len = self.rx_start = 0
        self.rssi_raw, self.snr_raw = 90, 28     # -45 dBm, +7 dB
        self.busy_flagged = False

    def key(self) -> tuple:
        return (self.freq_hz, self.sf, BW_HZ.get(self.bw), self.ldro, self.regs[0x0740], self.regs[0x0741])

    def dio1(self) -> bool:
        self.advance()
        return bool(self.irq & self.dio1_mask)

    def status(self) -> int:
        return (self.mode & 7) << 4

    def advance(self) -> None:
        if not self.powered:
            return
        now = self.clock()
        if self.mode == TX and now >= self.tx_end:
            self.irq |= IRQ_TX_DONE & self.irq_mask
            self.mode = STBY_RC
        if self.mode != RX:
            return
        if not self.regs[0x0736] & 0x04 and not self.iq_inverted:
            return   # errata 15.4: standard IQ with bit 2 clear hears nothing
        key = self.key()
        if not self.busy_flagged and self.air.busy_for(self, key, now):
            self.irq |= (IRQ_PREAMBLE | IRQ_HEADER_VALID) & self.irq_mask
            self.busy_flagged = True
        for t, collided in self.air.heard_by(self, key, self.rx_since, now, self.seen):
            self.seen.add(id(t))
            self.busy_flagged = False
            if collided or t.key[0] == 0:
                self.irq |= (IRQ_RX_DONE | IRQ_CRC_ERR) & self.irq_mask
            else:
                n = len(t.frame)
                for i, b in enumerate(t.frame):
                    self.buf[(self.rx_base + i) % 256] = b
                self.rx_len, self.rx_start = n, self.rx_base
                self.irq |= IRQ_RX_DONE & self.irq_mask
            if not self.rx_continuous:
                self.mode = STBY_RC
                break

    # --- SPI -----------------------------------------------------------------
    def spi(self, w: bytes) -> bytes:
        if not self.powered or not w:
            return bytes(len(w))
        self.advance()
        st = self.status()
        op, p = w[0], w[1:]
        r = bytearray([st] * len(w))

        def need(n):
            if len(p) < n:
                self.errors.append(f"opcode {op:#04x} with {len(p)} bytes, needs {n}")
                return False
            return True

        if op == 0x80 and need(1):                      # SetStandby
            self.mode = STBY_XOSC if p[0] else STBY_RC
        elif op == 0x84:                                 # SetSleep
            self.mode = SLEEP
        elif op == 0x8A and need(1):
            self.packet_type = p[0]
        elif op == 0x86 and need(4):
            frf = int.from_bytes(p[:4], "big")
            self.freq_hz = round(frf * 32e6 / (1 << 25))
        elif op == 0x8B and need(4):
            self.sf, self.bw, self.cr, self.ldro = p[0], p[1], p[2], p[3]
            if self.bw not in BW_HZ or not 5 <= self.sf <= 12 or not 1 <= self.cr <= 4:
                self.errors.append(f"bad modulation params {bytes(p[:4]).hex()}")
            elif bool(self.ldro) != ldro_needed(self.sf, BW_HZ[self.bw]):
                self.errors.append(f"LDRO {self.ldro} at SF{self.sf}/{BW_HZ[self.bw]} Hz")
        elif op == 0x8C and need(6):
            self.preamble = p[0] << 8 | p[1]
            self.implicit, self.payload_len, self.crc, self.iq_inverted = p[2], p[3], p[4], p[5]
            self.regs[0x0736] &= ~0x04                   # errata 15.4: the wrong default comes back
        elif op == 0x8E and need(2):
            self.tx_power = p[0] - 256 if p[0] > 127 else p[0]
        elif op == 0x8F and need(2):
            self.tx_base, self.rx_base = p[0], p[1]
        elif op == 0x08 and need(8):
            self.irq_mask = p[0] << 8 | p[1]
            self.dio1_mask = p[2] << 8 | p[3]
        elif op == 0x02 and need(2):
            self.irq &= ~(p[0] << 8 | p[1])
        elif op == 0x12 and need(3):
            r[2], r[3] = self.irq >> 8, self.irq & 0xFF
        elif op == 0x13 and need(3):
            r[2], r[3] = self.rx_len, self.rx_start
        elif op == 0x14 and need(4):
            r[2], r[3], r[4] = self.rssi_raw, self.snr_raw, self.rssi_raw
        elif op == 0x0D and need(3):
            a = p[0] << 8 | p[1]
            for i, b in enumerate(p[2:]):
                self.regs[a + i] = b
        elif op == 0x1D and need(3):
            a = p[0] << 8 | p[1]
            for i in range(len(w) - 4):
                r[4 + i] = self.regs.get(a + i, 0)
        elif op == 0x0E and need(1):
            for i, b in enumerate(p[1:]):
                self.buf[(p[0] + i) % 256] = b
        elif op == 0x1E and need(2):
            for i in range(len(w) - 3):
                r[3 + i] = self.buf[(p[0] + i) % 256]
        elif op == 0x83 and need(3):
            self._tx()
        elif op == 0x82 and need(3):
            self.mode = RX
            self.rx_continuous = p[:3] == b"\xff\xff\xff"
            self.rx_since = self.clock()
            self.busy_flagged = False
        elif op in (0x89, 0x98, 0x96, 0x9D, 0x97, 0x95, 0x07, 0x17, 0xC0, 0x15):
            pass                                         # accepted; nothing to model
        else:
            self.errors.append(f"unknown opcode {op:#04x}")
        return bytes(r)

    def _tx(self) -> None:
        if self.packet_type != 1 or self.mode not in (STBY_RC, STBY_XOSC, FS):
            self.errors.append(f"SetTx with packet type {self.packet_type} in mode {self.mode}")
            return
        if self.fe_mode != 2:
            self.errors.append(f"transmitting with the front end in mode {self.fe_mode}")
        frame = bytes(self.buf[(self.tx_base + i) % 256] for i in range(self.payload_len))
        bw = BW_HZ[self.bw]
        dur = airtime(self.sf, bw, self.cr + 4, self.preamble, len(frame), bool(self.ldro))
        now = self.clock()
        self.mode, self.tx_end = TX, now + dur
        pre = (self.preamble + 4.25) * (1 << self.sf) / bw
        self.air.send(Tx(self, frame, self.key(), now, now + dur, pre, (1 << self.sf) / bw))
        self.sent.append({"frame": frame, "at": now, "airtime": dur, "power": self.tx_power,
                          "preamble": self.preamble, "crc": self.crc, "implicit": self.implicit,
                          "iq_inverted": self.iq_inverted, "sync": (self.regs[0x0740], self.regs[0x0741]),
                          "freq": self.freq_hz, "sf": self.sf, "bw": bw, "cr": self.cr + 4})


class RNodePeer:
    """Another radio on the air speaking RNode's frame format: what an RNode
    attached to Python RNS would put on the air and accept from it. Its
    framing is written here from rnode.ino, separately from the firmware's."""
    def __init__(self, air: Air, freq_hz: int, sf: int, bw_hz: int, cr: int = 5, seed: int = 1):
        self.air, self.clock = air, air.clock
        self.freq_hz, self.sf, self.bw_hz, self.cr = freq_hz, sf, bw_hz, cr
        self.ldro = int(ldro_needed(sf, bw_hz))
        sym = (1 << sf) / bw_hz * 1000
        bitrate = sf * ((4 / cr) / ((1 << sf) / (bw_hz / 1000))) * 1000
        target = 24 - (18 if bitrate > 30000 else 0)
        self.preamble = 18 if target / sym < 18 else math.ceil(target / sym)
        self.rng = random.Random(seed)
        self.busy_until = 0.0
        self.since = self.clock()
        self.seen: set = set()
        self.seq = None
        self.part = b""
        self.frames: list[bytes] = []
        self.packets: list[bytes] = []
        self.crc_errors = 0

    def key(self) -> tuple:
        return (self.freq_hz, self.sf, self.bw_hz, self.ldro, 0x14, 0x24)

    def _frame(self, frame: bytes) -> None:
        now = max(self.clock(), self.busy_until)
        dur = airtime(self.sf, self.bw_hz, self.cr, self.preamble, len(frame), bool(self.ldro))
        pre = (self.preamble + 4.25) * (1 << self.sf) / self.bw_hz
        self.air.send(Tx(self, frame, self.key(), now, now + dur, pre, (1 << self.sf) / self.bw_hz))
        self.busy_until = now + dur

    def send(self, packet: bytes, header: int | None = None) -> float:
        """Queue a packet as RNode would; returns when its last frame ends."""
        assert 0 < len(packet) <= 508
        h = (self.rng.randrange(256) if header is None else header) & 0xF0
        if len(packet) <= 254:
            self._frame(bytes([h]) + packet)
        else:
            h |= 0x01
            self._frame(bytes([h]) + packet[:254])
            self._frame(bytes([h]) + packet[254:])
        return self.busy_until

    def send_frame(self, frame: bytes) -> float:
        self._frame(frame)
        return self.busy_until

    def poll(self) -> list[bytes]:
        """Take in what has arrived; returns the packets completed since the last poll."""
        new = []
        for t, collided in self.air.heard_by(self, self.key(), self.since, self.clock(), self.seen):
            self.seen.add(id(t))
            if collided:
                self.crc_errors += 1
                continue
            f = t.frame
            self.frames.append(f)
            header, data = f[0], f[1:]
            seq, split = header >> 4, bool(header & 0x01)
            if split and self.seq is None:
                self.seq, self.part = seq, data
            elif split and seq == self.seq:
                new.append(self.part + data)
                self.seq, self.part = None, b""
            elif split:
                self.seq, self.part = seq, data
            else:
                self.seq, self.part = None, b""
                new.append(data)
        self.packets += new
        return new


class MeshtasticPeer:
    """A Meshtastic node, as far as its radio goes: a preset's channel (LongFast,
    US, by default: 906.875 MHz, SF11, 250 kHz, 4/5), sync word 0x2B (RadioLib
    writes it to an SX126x as 0x24 0xB4), a 16-symbol preamble, explicit header,
    CRC on. Each packet starts with the 16-byte header Meshtastic sends in the
    clear, written here from its firmware's RadioInterface.h (PacketHeader,
    little-endian), separately from the gateway's gw_mesht.c. The payload is
    stand-in bytes: the real one is encrypted and nobody here reads it."""
    def __init__(self, air: Air, node_id: int, freq_hz: int = 906_875_000, sf: int = 11,
                 bw_hz: int = 250_000, cr: int = 5):
        self.air, self.clock = air, air.clock
        self.node_id = node_id
        self.freq_hz, self.sf, self.bw_hz, self.cr = freq_hz, sf, bw_hz, cr
        self.ldro = int((1 << sf) * 1000 / bw_hz >= 16)   # Meshtastic's rule (RadioLibInterface.h)
        self.preamble = 16
        self.busy_until = 0.0
        self.next_id = 0x1000

    def key(self) -> tuple:
        return (self.freq_hz, self.sf, self.bw_hz, self.ldro, 0x24, 0xB4)

    @staticmethod
    def header(to: int, sender: int, pid: int, hop_limit: int, hop_start: int, want_ack: bool = False,
               via_mqtt: bool = False, channel: int = 8, next_hop: int = 0, relay_node: int = 0) -> bytes:
        flags = (hop_limit & 0x07) | (0x08 if want_ack else 0) | (0x10 if via_mqtt else 0) | ((hop_start << 5) & 0xE0)
        return struct.pack("<IIIBBBB", to, sender, pid, flags, channel, next_hop, relay_node)

    def send(self, to: int = 0xFFFFFFFF, pid: int | None = None, hop_limit: int = 3, hop_start: int = 3,
             sender: int | None = None, payload: bytes = bytes(24), **kw) -> float:
        """Put one packet on the air (sender defaults to this node: pass another to
        relay someone else's packet). Returns when it ends."""
        if pid is None:
            pid, self.next_id = self.next_id, self.next_id + 1
        frame = self.header(to, self.node_id if sender is None else sender, pid, hop_limit, hop_start, **kw) + payload
        assert len(frame) <= 255
        now = max(self.clock(), self.busy_until)
        dur = airtime(self.sf, self.bw_hz, self.cr, self.preamble, len(frame), bool(self.ldro))
        pre = (self.preamble + 4.25) * (1 << self.sf) / self.bw_hz
        self.air.send(Tx(self, frame, self.key(), now, now + dur, pre, (1 << self.sf) / self.bw_hz))
        self.busy_until = now + dur
        return self.busy_until

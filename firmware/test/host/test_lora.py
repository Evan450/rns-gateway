# test_lora.py - the LoRa modem and RNode framing, against the SX1262 model.
# Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
import ctypes
import math
import random

import pytest

import corelib
from radio import RX, SLEEP, Air, RNodePeer, SX1262

FREQ = 915_000_000


class Stats(ctypes.Structure):
    _fields_ = [(n, ctypes.c_uint32) for n in ("tx_packets", "tx_frames", "rx_frames", "rx_packets",
                                               "rx_crc_errors", "tx_dropped", "tx_timeouts", "chip_errors")] + \
               [("last_rssi", ctypes.c_int), ("last_snr_x4", ctypes.c_int)]


class LoRaRig:
    """The firmware's modem, an SX1262 model under it, and an RNode-like peer on the same air."""

    def __init__(self, lib, sf=8, bw=125_000, cr=5, dbm=10, chip=True):
        self.lib, self.t = lib, 0.0
        self.air = Air(lambda: self.t)
        self.chip = SX1262(self.air, lambda: self.t)
        self.peer = RNodePeer(self.air, FREQ, sf, bw, cr)
        self.got: list[bytes] = []
        self.modes: list[int] = []

        def spi(w, r, n):
            if not chip:
                return 0   # nothing on the bus: MISO reads zeros
            out = self.chip.spi(bytes(w[:n]))
            for i in range(n):
                r[i] = out[i]
            return 0

        def ctl(op):
            if op == 0:
                self.chip.reset()
            elif op == 1:
                return int(self.chip.dio1())
            else:
                self.chip.fe_mode = op - 10
                self.modes.append(op - 10)
            return 0

        self._cb = (corelib.SPI_CB(spi), corelib.CTL_CB(ctl))   # keep references
        self.rc = lib.host_lora_start(self._cb[0], self._cb[1], FREQ, bw, sf, cr, dbm, 12345, 0)

    def send(self, pkt: bytes) -> bool:
        return bool(self.lib.host_lora_send(pkt, len(pkt)))

    def run(self, seconds: float, step: float = 0.002) -> list[bytes]:
        out = ctypes.create_string_buffer(508)
        end = self.t + seconds
        new = []
        while self.t < end:
            self.t += step
            n = self.lib.host_lora_poll(int(self.t * 1000), out)
            if n:
                new.append(out.raw[:n])
            self.peer.poll()
        self.got += new
        return new

    def stats(self) -> Stats:
        s = Stats()
        self.lib.host_lora_stats(ctypes.byref(s))
        return s


@pytest.fixture
def lora(core_lib):
    def make(**kw):
        return LoRaRig(core_lib, **kw)
    return make


# ---- RNode framing ----------------------------------------------------------

def split(lib, pkt, header=0xA0):
    buf = ctypes.create_string_buffer(2 * 255)
    flen = (ctypes.c_size_t * 2)()
    n = lib.host_rnode_split(pkt, len(pkt), header, buf, flen)
    return [buf.raw[i * 255:i * 255 + flen[i]] for i in range(n)]


@pytest.mark.parametrize("n", [1, 100, 254, 255, 300, 507, 508])
def test_split_matches_rnode(core_lib, n):
    pkt = bytes(random.Random(n).randrange(256) for _ in range(n))
    frames = split(core_lib, pkt, 0xA7)               # the low nibble is RNode's flags: ignored
    if n <= 254:
        assert frames == [bytes([0xA0]) + pkt]
    else:
        assert frames == [bytes([0xA1]) + pkt[:254], bytes([0xA1]) + pkt[254:]]
    assert all(len(f) <= 255 for f in frames)


def test_split_refuses_empty_and_oversize(core_lib):
    assert split(core_lib, b"") == [] and split(core_lib, bytes(509)) == []


def rx(lib, frames):
    out = ctypes.create_string_buffer(508)
    got = []
    lib.host_rnode_reset()
    for f in frames:
        n = lib.host_rnode_rx(f, len(f), out)
        if n:
            got.append(out.raw[:n])
    return got


def test_reassembly_follows_rnode_including_odd_input(core_lib):
    a, b = bytes(range(254)), bytes(range(50))
    assert rx(core_lib, [b"\x31" + a, b"\x31" + b]) == [a + b]
    assert rx(core_lib, [b"\x30" + b]) == [b]
    # a whole frame throws away a pending half
    assert rx(core_lib, [b"\x31" + a, b"\x50" + b, b"\x31" + b]) == [b]
    # a split frame with another sequence starts over
    assert rx(core_lib, [b"\x31" + a, b"\x71" + a, b"\x71" + b]) == [a + b]
    # two packets in a row, same sequence number by chance
    assert rx(core_lib, [b"\x31" + a, b"\x31" + b, b"\x31" + a, b"\x31" + b]) == [a + b, a + b]


def test_firmware_and_peer_framing_agree(core_lib):
    # The peer's framing (sim/radio.py) was written separately from gw_rnode.c.
    clock = [0.0]
    air = Air(lambda: clock[0])
    a, b = RNodePeer(air, FREQ, 8, 125_000, seed=2), RNodePeer(air, FREQ, 8, 125_000, seed=3)
    for n in (10, 254, 255, 400, 508):
        pkt = bytes(random.Random(n).randrange(256) for _ in range(n))
        for f in split(core_lib, pkt, 0x90):          # firmware frames, the peer's reassembly
            end = a.send_frame(f)
        clock[0] = end + 0.01
        assert b.poll() == [pkt]
        air.txs.clear()
        end = b.send(pkt)                              # the peer's frames, the firmware's reassembly
        frames = [t.frame for t in air.txs]
        clock[0] = end + 0.01
        a.poll()
        assert rx(core_lib, frames) == [pkt]
        air.txs.clear()


# ---- figures RNode derives ----------------------------------------------------

@pytest.mark.parametrize("sf,bw,cr", [(7, 125_000, 5), (8, 125_000, 5), (9, 125_000, 5), (10, 250_000, 8),
                                      (12, 125_000, 5), (7, 500_000, 5), (5, 500_000, 5)])
def test_bitrate_and_preamble_match_rnode(core_lib, sf, bw, cr):
    bitrate = int(sf * ((4.0 / cr) / ((2 ** sf) / (bw / 1000.0))) * 1000.0)
    assert core_lib.host_lora_bitrate(bw, sf, cr) in (bitrate, bitrate - 1, bitrate + 1)   # float vs double
    sym = (2 ** sf) / bw * 1000
    target = 24 - (18 if bitrate > 30000 else 0)
    want = 18 if target / sym < 18 else math.ceil(target / sym)
    assert core_lib.host_lora_preamble(bw, sf, cr) == want


# ---- the modem on the model ----------------------------------------------------

def test_start_sets_the_chip_up_as_rnode_does(lora):
    r = lora(sf=12, bw=125_000)                       # SF12/125 kHz needs low data rate optimisation
    assert r.rc == 0 and r.chip.errors == []
    c = r.chip
    assert c.packet_type == 1 and c.freq_hz == FREQ
    assert (c.sf, c.bw, c.cr, c.ldro) == (12, 0x04, 1, 1)
    assert (c.regs[0x0740], c.regs[0x0741]) == (0x14, 0x24)
    assert c.regs[0x0736] & 0x04                       # errata 15.4 applied after SetPacketParams
    assert c.regs[0x0889] & 0x04 and c.regs[0x08D8] & 0x1E == 0x1E
    assert (c.preamble, c.implicit, c.crc, c.iq_inverted) == (18, 0, 1, 0)
    assert c.mode == 5 and c.rx_continuous and r.modes[-1] == 1   # listening, front end on receive
    assert c.tx_power == 10


def test_no_chip_means_no_radio(lora):
    r = lora(chip=False)
    assert r.rc != 0 and r.lib.host_lora_state() == 0
    assert not r.send(b"x")


def test_parking_puts_a_listening_radio_to_sleep(lora):
    # The low-battery sleep starts from a fresh boot, with the chip still
    # listening from before the restart: about 5 mA, for as long as it's flat.
    r = lora()
    assert r.chip.mode == RX and r.chip.fe_mode == 1
    assert r.lib.host_lora_park() == 0
    assert r.chip.mode == SLEEP and r.chip.fe_mode == 0 and r.chip.errors == []


def test_a_small_packet_goes_out_as_one_rnode_frame(lora):
    r = lora()
    pkt = b"hello mesh" * 5
    assert r.send(pkt)
    r.run(1.0)
    assert r.chip.errors == []                        # the front end was on transmit for it
    assert len(r.chip.sent) == 1
    f = r.chip.sent[0]["frame"]
    assert f[1:] == pkt and f[0] & 0x0F == 0
    assert r.peer.packets == [pkt]
    assert r.modes[-1] == 1 and r.chip.mode == 5      # back to listening
    s = r.stats()
    assert (s.tx_packets, s.tx_frames) == (1, 1)


def test_a_big_packet_goes_out_as_two_frames(lora):
    r = lora()
    pkt = bytes(random.Random(7).randrange(256) for _ in range(357))
    r.send(pkt)
    r.run(2.0)
    frames = [s["frame"] for s in r.chip.sent]
    assert [len(f) for f in frames] == [255, 104]
    assert frames[0][0] == frames[1][0] and frames[0][0] & 1
    assert r.peer.packets == [pkt]
    assert r.stats().tx_packets == 1 and r.stats().tx_frames == 2


def test_packets_from_an_rnode_arrive_whole(lora):
    r = lora()
    small, big = b"from the mesh", bytes(random.Random(3).randrange(256) for _ in range(450))
    r.peer.send(small)
    r.peer.send(big)
    got = r.run(2.0)
    assert got == [small, big]
    s = r.stats()
    assert (s.rx_frames, s.rx_packets, s.rx_crc_errors) == (3, 2, 0)
    assert s.last_rssi == -45


def test_it_waits_for_a_frame_on_the_air_before_talking(lora):
    r = lora(sf=9)
    end = r.peer.send(bytes(200))                     # a long frame starts now
    r.run(0.05)                                       # well into it
    r.send(b"me next")
    r.run(1.5)
    assert len(r.chip.sent) == 1
    assert r.chip.sent[0]["at"] >= end                # not over the top of it
    assert r.peer.crc_errors == 0 and r.got == [bytes(200)]


def test_colliding_frames_count_as_crc_errors(lora):
    r = lora()
    other = RNodePeer(r.air, FREQ, 8, 125_000, seed=9)
    r.peer.send(bytes(100))
    other.send(bytes(120))                            # same moment, same channel
    r.run(1.0)
    assert r.got == [] and r.stats().rx_crc_errors >= 1


def test_another_channel_is_not_heard(lora):
    r = lora()
    elsewhere = RNodePeer(r.air, FREQ + 500_000, 8, 125_000)
    slower = RNodePeer(r.air, FREQ, 9, 125_000)
    elsewhere.send(b"a")
    slower.send(b"b")
    r.run(1.0)
    assert r.got == [] and r.stats().rx_frames == 0


def test_a_full_queue_drops_rather_than_blocks(lora):
    r = lora()
    sent = [r.send(bytes([i]) * 200) for i in range(6)]
    assert sent == [True] * 4 + [False] * 2
    assert not r.send(bytes(509))
    assert r.stats().tx_dropped == 3
    r.run(4.0)
    assert len(r.peer.packets) == 4


def test_back_and_forth_with_a_peer(lora):
    r = lora()
    for i in range(5):
        r.peer.send(f"ping {i}".encode())
        r.run(0.4)
        r.send(f"pong {i}".encode())
        r.run(0.6)
    assert r.got == [f"ping {i}".encode() for i in range(5)]
    assert r.peer.packets == [f"pong {i}".encode() for i in range(5)]
    assert r.chip.errors == []

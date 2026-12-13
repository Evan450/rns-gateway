# test_mesht.py - noticing Meshtastic: its header, the table of nodes, and the radio's visits.
# Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
import ctypes

import pytest

from radio import MeshtasticPeer
from test_lora import FREQ, LoRaRig

LONGFAST = (906_875_000, 250_000, 11, 5)   # Meshtastic's US default: slot 20 of 104
hdr = MeshtasticPeer.header


def parse(lib, frame):
    f = (ctypes.c_uint32 * 10)()
    if not lib.host_mesht_parse(frame, len(frame), f):
        return None
    keys = ("to", "from", "id", "hop_limit", "hop_start", "want_ack", "via_mqtt", "channel", "next_hop", "relay_node")
    return dict(zip(keys, f))


def stat(lib, name):
    names = ("packets", "copies", "crc_errors", "too_short", "windows", "listened_ms", "count", "last_ms", "heard_any")
    return lib.host_mesht_stat(names.index(name))


def nodes(lib):
    out, i = {}, 0
    v = (ctypes.c_int32 * 7)()
    while lib.host_mesht_node(i, v):
        n = dict(zip(("id", "first_ms", "last_ms", "packets", "rssi", "snr_x4", "hops"), v))
        out[n["id"] & 0xFFFFFFFF] = n
        i += 1
    return out


def heard(lib, frame, now, rssi=-80):
    lib.host_mesht_frame(frame, len(frame), rssi, 20, now)


# ---- the header ---------------------------------------------------------------

def test_header_reads_as_meshtastic_writes_it(core_lib):
    # every field at a value that shows up if a byte or a bit lands in the wrong place
    f = hdr(0xA1B2C3D4, 0x11223344, 0x55667788, hop_limit=5, hop_start=7, want_ack=True, via_mqtt=True,
            channel=0x9E, next_hop=0x42, relay_node=0x44) + b"payload"
    assert parse(core_lib, f) == {"to": 0xA1B2C3D4, "from": 0x11223344, "id": 0x55667788, "hop_limit": 5,
                                  "hop_start": 7, "want_ack": 1, "via_mqtt": 1, "channel": 0x9E,
                                  "next_hop": 0x42, "relay_node": 0x44}
    assert parse(core_lib, hdr(0xFFFFFFFF, 1, 2, 0, 0)) == {"to": 0xFFFFFFFF, "from": 1, "id": 2, "hop_limit": 0,
                                                            "hop_start": 0, "want_ack": 0, "via_mqtt": 0,
                                                            "channel": 8, "next_hop": 0, "relay_node": 0}


def test_a_header_needs_all_16_bytes(core_lib):
    assert parse(core_lib, bytes(15)) is None and parse(core_lib, bytes(16)) is not None


@pytest.mark.parametrize("start,limit,hops", [(3, 3, 0), (3, 1, 2), (7, 0, 7), (0, 3, 255), (2, 3, 255)])
def test_hops_come_from_hop_start_less_hop_limit(core_lib, start, limit, hops):
    # hop_start 0 is a sender older than Meshtastic 2.3; a limit above the start is nonsense
    f = hdr(0xFFFFFFFF, 9, 1, limit, start)
    assert core_lib.host_mesht_hops(f, len(f)) == hops


# ---- the table ------------------------------------------------------------------

def test_counts_senders_not_relays_and_a_relayed_copy_once(core_lib):
    lib = core_lib
    lib.host_mesht_reset()
    heard(lib, hdr(0xFFFFFFFF, 0xAAAA0001, 100, 3, 3) + bytes(20), 1000, rssi=-70)       # A, heard directly
    heard(lib, hdr(0xFFFFFFFF, 0xAAAA0001, 100, 2, 3, relay_node=0x02) + bytes(20), 1300, rssi=-95)  # A's, relayed by B
    heard(lib, hdr(0xFFFFFFFF, 0xAAAA0002, 7, 3, 3) + bytes(20), 2000)                   # B's own
    heard(lib, hdr(0xFFFFFFFF, 0xAAAA0003, 1, 1, 3) + bytes(20), 3000)                   # C, two hops away
    n = nodes(lib)
    assert set(n) == {0xAAAA0001, 0xAAAA0002, 0xAAAA0003}
    assert n[0xAAAA0001]["hops"] == 0 and n[0xAAAA0001]["packets"] == 2 and n[0xAAAA0001]["rssi"] == -95
    assert n[0xAAAA0003]["hops"] == 2
    assert stat(lib, "packets") == 3 and stat(lib, "copies") == 1
    direct = ctypes.c_uint()
    assert lib.host_mesht_nodes(3000, 60_000, ctypes.byref(direct)) == 3 and direct.value == 2
    # only C was heard in the last half second
    assert lib.host_mesht_nodes(3000, 500, ctypes.byref(direct)) == 1 and direct.value == 0


def test_hop_count_is_the_fewest_seen_and_unknown_never_wins(core_lib):
    lib = core_lib
    lib.host_mesht_reset()
    heard(lib, hdr(0xFFFFFFFF, 5, 1, 1, 3), 10)       # 2 hops
    heard(lib, hdr(0xFFFFFFFF, 5, 2, 0, 0), 20)       # an old sender's: unknown
    assert nodes(lib)[5]["hops"] == 2
    heard(lib, hdr(0xFFFFFFFF, 5, 3, 3, 3), 30)       # then directly
    assert nodes(lib)[5]["hops"] == 0


def test_rejects_short_frames_and_impossible_senders(core_lib):
    lib = core_lib
    lib.host_mesht_reset()
    heard(lib, bytes(10), 1)
    heard(lib, hdr(0xFFFFFFFF, 0, 1, 3, 3), 2)
    heard(lib, hdr(0, 0xFFFFFFFF, 1, 3, 3), 3)
    assert stat(lib, "too_short") == 3 and stat(lib, "count") == 0 and not stat(lib, "heard_any")


def test_a_full_table_forgets_whoever_was_heard_longest_ago(core_lib):
    lib = core_lib
    lib.host_mesht_reset()
    for i in range(32):
        heard(lib, hdr(0xFFFFFFFF, 1000 + i, 1, 3, 3), 100 + i)
    heard(lib, hdr(0xFFFFFFFF, 1000, 2, 3, 3), 500)   # the first one again: now the freshest
    heard(lib, hdr(0xFFFFFFFF, 9999, 1, 3, 3), 600)   # a 33rd: 1001 is the stalest, it goes
    n = nodes(lib)
    assert len(n) == 32 and 9999 in n and 1000 in n and 1001 not in n


# ---- the radio's visits ---------------------------------------------------------

class Rig(LoRaRig):
    """The LoRa rig, plus visits to LongFast (window_s every every_s) and Meshtastic nodes on the air."""
    def __init__(self, lib, window_s=2.0, every_s=10.0, **kw):
        super().__init__(lib, **kw)
        lib.host_lora_peek(*LONGFAST, int(window_s * 1000), int(every_s * 1000), 0)
        self.window_s, self.every_s = window_s, every_s

    def node(self, node_id, **kw):
        return MeshtasticPeer(self.air, node_id, *LONGFAST[:1], sf=LONGFAST[2], bw_hz=LONGFAST[1], cr=LONGFAST[3], **kw)


def test_hears_meshtastic_only_on_a_visit(core_lib):
    rig = Rig(core_lib)                        # first visit 10 s in, for 2 s
    a = rig.node(0x0A0A0A0A)
    rig.run(4.0)
    a.send()                                   # t = 4: the radio is on Reticulum's channel
    rig.run(6.5)                               # into the visit
    assert core_lib.host_lora_peeking()
    a.send()                                   # t = 10.5
    rig.run(1.0)
    assert stat(core_lib, "packets") == 1
    n = nodes(core_lib)[0x0A0A0A0A]
    assert n["hops"] == 0 and n["rssi"] == -45   # the model's -45 dBm
    rig.run(1.0)
    assert not core_lib.host_lora_peeking()
    assert stat(core_lib, "windows") == 1 and stat(core_lib, "listened_ms") == pytest.approx(2000, abs=5)
    # Reticulum's own counters never saw any of it
    s = rig.stats()
    assert s.rx_frames == 0 and s.rx_crc_errors == 0


def test_the_chip_is_set_as_meshtastic_sets_its_radio_and_put_back_after(core_lib):
    rig = Rig(core_lib)
    chip = rig.chip
    before = (chip.freq_hz, chip.sf, chip.bw, chip.cr, chip.preamble, chip.regs[0x0740], chip.regs[0x0741])
    assert before[0] == FREQ and before[5:] == (0x14, 0x24)
    rig.run(10.5)
    assert core_lib.host_lora_peeking()
    assert (chip.freq_hz, chip.sf, chip.bw, chip.cr, chip.preamble, chip.regs[0x0740], chip.regs[0x0741], chip.ldro) == \
        (906_875_000, 11, 0x05, 1, 16, 0x24, 0xB4, 0)
    assert chip.regs[0x0736] & 0x04      # the IQ errata fix survives the retune
    rig.run(2.0)
    assert (chip.freq_hz, chip.sf, chip.bw, chip.cr, chip.preamble, chip.regs[0x0740], chip.regs[0x0741]) == before


def test_deaf_to_reticulum_on_a_visit_and_back_after(core_lib):
    rig = Rig(core_lib)
    rig.run(10.3)
    rig.peer.send(b"lost while away")           # t = 10.3: the radio is on LongFast
    rig.run(2.5)
    assert rig.got == []
    rig.peer.send(b"heard once back")
    rig.run(1.0)
    assert rig.got == [b"heard once back"]


def test_what_reticulum_queues_on_a_visit_goes_out_after_it(core_lib):
    rig = Rig(core_lib)
    rig.run(10.3)
    assert rig.send(b"waits for the visit to end")
    rig.run(1.0)
    assert rig.chip.sent == []                  # nothing sent on a visit, on any channel
    rig.run(2.0)
    assert [s["frame"][1:] for s in rig.chip.sent] == [b"waits for the visit to end"]
    assert rig.chip.sent[0]["at"] >= 12.0 and rig.peer.packets == [b"waits for the visit to end"]


def test_visits_repeat_and_a_damaged_frame_is_counted(core_lib):
    rig = Rig(core_lib, window_s=2.0, every_s=5.0)   # visits at 5-7, 12-14, 19-21
    a, b = rig.node(1), rig.node(2)
    rig.run(5.2)
    a.send()
    b.send()                                    # on top of a: both arrive damaged
    rig.run(7.0)                                # t = 12.2, in the second visit
    b.send()
    rig.run(9.0)                                # t = 21.2
    assert stat(core_lib, "windows") == 3 and stat(core_lib, "crc_errors") == 1
    assert set(nodes(core_lib)) == {2}


def test_off_unless_asked(core_lib):
    rig = LoRaRig(core_lib)
    core_lib.host_mesht_reset()
    MeshtasticPeer(rig.air, 3).send()
    rig.run(70.0, step=0.01)
    assert not core_lib.host_lora_peeking() and stat(core_lib, "windows") == 0 and rig.chip.freq_hz == FREQ


def test_a_zero_window_never_visits(core_lib):
    rig = Rig(core_lib, window_s=0, every_s=1.0)
    rig.run(65.0, step=0.01)
    assert stat(core_lib, "windows") == 0 and rig.chip.freq_hz == FREQ

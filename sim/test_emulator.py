# test_emulator.py - the real firmware, in QEMU, on a simulated board.
# Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
"""Each test boots firmware/build-qemu/flash.bin (fresh copy) in Espressif's
QEMU and works the board from outside: the switch, USB, the battery, the
button, a chip resetting. It checks what the firmware did through its log
lines, the board's pins (the hold, the lights) and its status page."""
import json
import socket
import struct
import time
import urllib.request
from pathlib import Path

import pytest

from radio import SLEEP, MeshtasticPeer, RNodePeer
from sdimage import make_fat16

BOOT = r"gw: BOOT n=(\d+) last_poweroff=(\S+) reset=(\S+)"


def boot(sim, n=1, poweroff="first-boot", reset="power-on", since=0):
    m = sim.wait_for(BOOT, timeout=40, since=since)
    assert m.groups() == (str(n), poweroff, reset), m.group(0)
    return m


def watch_lights(sim, seconds):
    """Sample the four lights every 20 ms; return which were seen on and seen off."""
    seen_on, seen_off = [False] * 4, [False] * 4
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        lit = sim.board.lit()
        for i in range(4):
            seen_on[i] |= lit[i]
            seen_off[i] |= not lit[i]
        time.sleep(0.02)
    return seen_on, seen_off


def test_an_emulator_that_wont_start_says_why(make_sim, monkeypatch):
    """QEMU used to be started again and again with the port it couldn't have,
    and the test waited two minutes to report that the box had said nothing."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as taken:
        taken.bind(("127.0.0.1", 0))
        monkeypatch.setattr("boardsim.free_port", lambda kind=None: taken.getsockname()[1])
        sim = make_sim()
        t0 = time.monotonic()
        with pytest.raises(RuntimeError, match="host forwarding"):
            sim.wait_for(r"gw: BOOT", timeout=20)
        assert time.monotonic() - t0 < 10


def test_boot_takes_the_hold_and_lights_power(make_sim):
    sim = make_sim()
    boot(sim)
    sim.wait_for(r"gw: POWER start running \(ok\)")
    assert sim.board.hold and sim.board.rail_on
    time.sleep(0.3)                    # the UI task's first pass lights it
    sim.wait_for(r"gw: CPU 160 MHz, 80 when idle")
    on, off = watch_lights(sim, 1.0)
    assert on[0] and not off[0]    # Power steady, for whoever switched it on
    assert not on[3]               # no Fault


def test_power_settles_to_a_blip_until_someone_presses_the_button(make_sim):
    """A steady light is a tenth of what the box runs on with its WiFi off."""
    sim = make_sim()
    boot(sim)
    sim.wait_for(r"gw: POWER start running \(ok\)")
    time.sleep(11)                     # it holds steady for 10 s
    lit = samples = 0
    on = [False] * 4
    end = time.monotonic() + 8.5       # two blips
    while time.monotonic() < end:
        now = sim.board.lit()
        on = [a or b for a, b in zip(on, now)]
        lit += now[0]
        samples += 1
        time.sleep(0.005)
    assert on == [True, False, False, False]
    assert lit / samples < 0.05        # 1% by design; the emulator's clock is looser
    sim.set(button=True)
    sim.wait_for(r"gw: BUTTON press n=1")
    sim.set(button=False)
    time.sleep(0.3)
    on, off = watch_lights(sim, 1.0)
    assert on[0] and not off[0]


def test_switch_off_shuts_down_cleanly_and_the_next_boot_knows(make_sim):
    sim = make_sim()
    boot(sim)
    sim.wait_for(r"gw: NET ip=")
    ev = len(sim.events)
    t0 = time.monotonic()
    sim.set(switch_on=False)
    sim.wait_for(r"gw: POWER switch off")
    sim.wait_for(r"gw: NET http stopped")
    sim.wait_for(r"gw: SHUTDOWN safe")
    t_off = sim.wait_event("power off", since=ev)
    assert t_off - t0 < 2.0, f"took {t_off - t0:.2f} s from switch to power off"
    assert not sim.running and not sim.board.powered

    mark = sim.mark()
    sim.set(switch_on=True)
    boot(sim, n=2, poweroff="clean", since=mark)


def test_the_identity_survives_losing_the_settings(make_sim):
    # An unreadable settings partition gets erased, so the box can run. The
    # identity has to come through that: everyone's paths lead to its hash.
    ident = r"rns: RNS NODE identity=([0-9a-f]{32}) (\w+)"
    sim = make_sim()
    boot(sim)
    first = sim.wait_for(ident, timeout=60)
    assert first.group(2) == "new"
    mark, ev = sim.mark(), len(sim.events)
    sim.set(switch_on=False)
    sim.wait_event("power off", since=ev)
    with sim.lock, open(sim.flash, "r+b") as f:
        f.seek(0x9000)                                     # nvs, in partitions.csv
        f.write(bytes(0x6000))                             # what a failed erase can leave
    sim.set(switch_on=True)
    boot(sim, n=1, poweroff="first-boot", since=mark)      # the settings really are gone
    again = sim.wait_for(ident, timeout=60, since=mark)
    assert again.groups() == (first.group(1), "stored")


def test_pulling_the_battery_is_reported_as_unclean(make_sim):
    sim = make_sim()
    boot(sim)
    sim.wait_for(r"gw: POWER start running")
    time.sleep(0.5)
    mark = sim.mark()
    with sim.lock:
        sim._kill("power off")         # no shutdown: the power just goes
    boot(sim, n=2, poweroff="unclean", since=mark)


def test_a_reset_mid_shutdown_still_finishes_it(make_sim):
    # The expander runs from the Heltec's always-on 3.3 V, so it keeps its hold
    # latch through an ESP32 reset, and the rebooted firmware finds the switch
    # off and finishes. (Carrier rev B fed it from a rail that a reset drops:
    # the power went mid-shutdown and the next boot was "unclean".)
    sim = make_sim()
    boot(sim)
    sim.wait_for(r"gw: POWER start running")
    sim.board.test.flags = sim.board.test.CRASH_IN_SHUTDOWN
    sim.set(switch_on=False)
    sim.wait_for(r"gw: TEST crashing in shutdown")
    mark, ev = sim.mark(), len(sim.events)
    sim.wait_event("esp reset", since=ev)
    boot(sim, n=2, poweroff="unclean", since=mark)
    sim.wait_for(r"gw: POWER start shutting-down \(switch already off\)", since=mark)
    sim.wait_for(r"gw: SHUTDOWN safe", since=mark)
    sim.wait_event("power off")
    mark = sim.mark()
    sim.set(switch_on=True)
    boot(sim, n=3, poweroff="clean", since=mark)


@pytest.mark.xfail(strict=True, reason="Espressif QEMU 9.2.2 (2026-04-17) doesn't emulate the timer-group "
                   "watchdog the task watchdog runs on: 32 s of hang, no interrupt, no reset. "
                   "If this starts passing, QEMU gained it: drop the mark.")
def test_task_watchdog_catches_a_hung_shutdown(make_sim):
    sim = make_sim()
    boot(sim)
    sim.wait_for(r"gw: POWER start running")
    sim.board.test.flags = sim.board.test.HANG_IN_SHUTDOWN
    sim.set(switch_on=False)
    sim.wait_for(r"gw: TEST hanging in shutdown")
    sim.wait_for(r"[Tt]ask watchdog got triggered", timeout=8)   # 5 s timeout + margin


def test_a_reset_power_controller_gets_its_hold_back(make_sim):
    sim = make_sim()
    boot(sim)
    sim.wait_for(r"gw: POWER start running")
    with sim.lock:
        sim.board.io.reset()          # a glitch: all inputs, hold gone
    assert not sim.board.hold
    sim.wait_for(r"gw: POWER hold was lost \(controller reset\): restored, 1 so far")
    assert sim.board.hold
    on, off = watch_lights(sim, 2.2)
    assert on[3] and off[3]            # Fault keeps blinking so someone notices


def test_battery_telemetry_matches_the_model(make_sim):
    sim = make_sim(vbat=3.912, current_a=0.0852, die_c=31.5)
    boot(sim)
    m = sim.wait_for(r"gw: TEL vbus=(\S+) i=(\S+) p=(\S+) q=\S+ e=\S+ t=(\S+) chg=(\S+)")
    v, i, p, t, chg = m.groups()
    assert abs(float(v) - 3.912) < 0.001
    assert abs(float(i) - 0.0852) < 0.00002
    assert abs(float(p) - 3.912 * 0.0852) < 0.001
    assert abs(float(t) - 31.5) < 0.05
    assert chg == "idle"


def test_battery_light_follows_charging_and_low_battery(make_sim):
    sim = make_sim()
    boot(sim)
    mark = sim.mark()
    sim.set(stat1_high=False)          # charger says charging
    sim.wait_for(r"chg=charging", since=mark)
    time.sleep(0.2)
    on, off = watch_lights(sim, 1.0)
    assert on[2] and not off[2]
    mark = sim.mark()
    sim.set(stat1_high=True, vbat=3.30)
    sim.wait_for(r"TEL vbus=3\.30\d .*chg=idle", since=mark)
    on, off = watch_lights(sim, 2.2)
    assert on[2] and off[2]            # slow blink
    mark = sim.mark()
    sim.set(stat1_high=False, stat2_high=False)   # impossible on a working charger
    sim.wait_for(r"chg=invalid", since=mark)
    on, off = watch_lights(sim, 2.2)
    assert on[3] and off[3]


def asleep(sim, since=0):
    """Everything that can be off is off, and only SW2 keeps the power on."""
    sim.wait_event("esp sleep 600", since=since)
    with sim.lock:
        b = sim.board
        return (not sim.running and b.powered and not b.hold and b.lit() == [False] * 4
                and not b.card_power and not b.ina.converting and b.radio.mode == SLEEP
                and b.radio.fe_mode == 0)


def test_a_flat_battery_puts_the_box_to_sleep_until_it_has_recovered(make_sim):
    sim = make_sim()
    boot(sim)
    sim.wait_for(r"rns: RNS NODE up", timeout=120)         # radio and network both going
    ev = len(sim.events)
    sim.set(vbat=3.15)
    sim.wait_for(r"gw: LOWBATT under 3\.20 V: closing everything")
    sim.wait_for(r"gw: NET http stopped")
    sim.sleep_scale = 1 / 100                              # 6 s asleep: time to look at it
    assert asleep(sim, since=ev)
    sim.sleep_scale = 1 / 600
    # The load is gone and the cell springs back, but it isn't charged: the box
    # looks, goes back to sleep, and writes nothing to flash.
    sim.set(vbat=3.35)
    mark, ev = sim.mark(), len(sim.events)
    sim.wait_for(r"gw: LOWBATT vbus=3\.35\d: asleep for 600 s", since=mark)
    sim.wait_event("esp sleep 600", since=ev)
    saved = sim.flash.read_bytes()
    mark, ev = sim.mark(), len(sim.events)
    sim.wait_for(r"gw: LOWBATT vbus=3\.35\d: asleep for 600 s", since=mark)
    sim.wait_event("esp sleep 600", since=ev)
    assert sim.flash.read_bytes() == saved
    assert not any("BOOT n=2" in l for _, l in sim.lines)
    mark = sim.mark()
    sim.set(vbat=3.60, stat1_high=False)                   # the sun came out
    boot(sim, n=2, poweroff="low-battery", since=mark)
    sim.wait_for(r"gw: POWER start running \(ok\)", since=mark)
    assert sim.board.hold


def test_the_switch_works_on_a_box_asleep_with_a_flat_battery(make_sim):
    sim = make_sim(vbat=3.10)
    sim.sleep_scale = 1 / 20                               # 30 s: it won't wake by itself here
    assert asleep(sim)                                     # too flat to start at all
    assert not any("BOOT n=" in l for _, l in sim.lines)
    ev = len(sim.events)
    sim.set(switch_on=False)
    sim.wait_event("power off", since=ev, timeout=2)       # nobody awake to do it: the switch does
    mark, ev = sim.mark(), len(sim.events)
    sim.set(switch_on=True)
    sim.wait_for(r"gw: LOWBATT vbus=3\.10\d: asleep", since=mark)
    assert asleep(sim, since=ev)


def test_usb_keeps_a_box_with_a_flat_battery_running(make_sim):
    sim = make_sim(vbat=3.10, current_a=-0.4, usb=True)    # the Heltec's charger feeds the cell
    boot(sim)
    mark = sim.mark()
    for _ in range(6):
        sim.wait_for(r"gw: TEL vbus=3\.10\d i=-0\.4", since=mark)
        mark = sim.mark()
    assert sim.running and not any("LOWBATT" in l for _, l in sim.lines)


def test_status_page_over_emulated_ethernet(make_sim):
    sim = make_sim(vbat=3.75)
    boot(sim)
    sim.wait_for(r"gw: NET ip=")
    sim.wait_for(r"gw: TEL vbus")
    url = f"http://127.0.0.1:{sim.http_port}/status"
    for _ in range(50):
        try:
            body = urllib.request.urlopen(url, timeout=3).read()
            break
        except OSError:
            time.sleep(0.2)
    else:
        raise AssertionError("status page never answered")
    s = json.loads(body)
    assert s["boots"] == 1 and s["power"] == "running" and s["last_poweroff"] == "first-boot"
    assert abs(s["battery_v"] - 3.75) < 0.001
    assert s["requests"] == 1


def test_booth_button(make_sim):
    sim = make_sim()
    boot(sim)
    sim.wait_for(r"gw: POWER start running")
    time.sleep(0.5)
    for n in (1, 2):
        sim.set(button=True)
        time.sleep(0.15)
        sim.set(button=False)
        sim.wait_for(rf"gw: BUTTON press n={n}")
        time.sleep(0.15)


def dns_query(port, qname, qtype=1, ident=0x4242):
    q = struct.pack(">HHHHHH", ident, 0x0100, 1, 0, 0, 0)
    q += b"".join(bytes([len(p)]) + p.encode() for p in qname.split(".")) + b"\0"
    q += struct.pack(">HH", qtype, 1)
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(2)
    try:
        for _ in range(20):          # the first datagrams can arrive before the box listens
            s.sendto(q, ("127.0.0.1", port))
            try:
                r, _ = s.recvfrom(512)
                return q, r
            except socket.timeout:
                continue
    finally:
        s.close()
    raise AssertionError("no DNS answer")


def test_dns_answers_every_name_with_the_box(make_sim):
    # The captive portal: whatever a phone looks up, it reaches the booth.
    sim = make_sim()
    boot(sim)
    m = sim.wait_for(r"gw: NET dns answering every name with (\S+)")
    box = m.group(1)                   # QEMU's guest address, 10.0.2.15
    for name in ("connectivitycheck.gstatic.com", "captive.apple.com", "example.org"):
        q, r = dns_query(sim.dns_port, name)
        ident, flags, qd, an = struct.unpack(">HHHH", r[:8])
        assert ident == 0x4242 and flags & 0x8000 and (qd, an) == (1, 1)
        assert socket.inet_ntoa(r[-4:]) == box
    q, r = dns_query(sim.dns_port, "example.org", qtype=28)   # AAAA: no IPv6 here
    assert struct.unpack(">H", r[6:8])[0] == 0
    s = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{sim.http_port}/status", timeout=5).read())
    assert s["net"]["dns_answered"] >= 4


def sd_status(sim):
    return json.loads(urllib.request.urlopen(f"http://127.0.0.1:{sim.http_port}/status", timeout=5).read())["sd"]


def test_a_card_is_powered_mounted_and_released(make_sim, tmp_path):
    img = make_fat16(tmp_path / "card.img", mb=64)
    sim = make_sim(sd_image=img)
    boot(sim)
    sim.wait_for(r"gw: NET ip=")
    time.sleep(1.5)
    assert not sim.board.card_power    # no card in the socket: no power
    mark = sim.mark()
    sim.set(card_in=True)
    m = sim.wait_for(r"gw: SD mounted name=\S* size_mb=(\d+) free_mb=(\d+) khz=(\d+)", since=mark)
    size, free, khz = map(int, m.groups())
    assert 60 <= size <= 64 and 60 <= free <= size
    assert sim.board.card_power
    s = sd_status(sim)
    assert s["card"] and s["mounted"] and s["powered"] and s["size_mb"] == size
    mark = sim.mark()
    sim.set(card_in=False)
    sim.wait_for(r"gw: SD unmounted \(card removed\), card power off", since=mark)
    assert not sim.board.card_power
    assert not sd_status(sim)["mounted"]


def test_a_card_that_wont_mount_is_never_formatted(make_sim, tmp_path):
    img = tmp_path / "blank.img"
    with open(img, "wb") as f:
        f.truncate(16 * 2**20)         # no file system: maybe someone's other data
    sim = make_sim(sd_image=img, card_in=True)
    boot(sim)
    sim.wait_for(r"gw: SD mount failed: .* not formatted")
    time.sleep(2.5)                    # and it doesn't keep power-cycling the card trying
    assert not sim.board.card_power
    assert sum("SD mount failed" in line for _, line in sim.lines) == 1
    with open(img, "rb") as f:
        assert f.read() == bytes(16 * 2**20)


def test_switching_off_unmounts_the_card_first(make_sim, tmp_path):
    img = make_fat16(tmp_path / "card.img", mb=32)
    sim = make_sim(sd_image=img, card_in=True)
    boot(sim)
    sim.wait_for(r"gw: SD mounted")
    mark = sim.mark()
    sim.set(switch_on=False)
    sim.wait_for(r"gw: SD unmounted \(shutting down\)", since=mark)
    sim.wait_for(r"gw: SHUTDOWN safe", since=mark)
    assert not sim.board.card_power or not sim.board.powered
    order =[line for _, line in sim.lines[mark:] if "SD unmounted" in line or "SHUTDOWN safe" in line]
    assert "SD unmounted" in order[0] and "SHUTDOWN safe" in order[1]


def test_on_usb_switch_off_halts_and_switch_on_restarts(make_sim):
    sim = make_sim(usb=True)
    boot(sim)
    sim.wait_for(r"gw: POWER start running")
    sim.set(switch_on=False)
    sim.wait_for(r"gw: POWER released")
    time.sleep(2.0)
    assert sim.running                 # USB keeps it alive; it just waits
    mark = sim.mark()
    sim.set(switch_on=True)
    ev = len(sim.events)
    sim.wait_for(r"gw: POWER switch on again: restarting", since=mark)
    sim.wait_event("esp reset", since=ev)
    boot(sim, n=2, poweroff="clean", since=mark)


# ---- LoRa ---------------------------------------------------------------------
# Two announces made by Python RNS 1.6.2 (sim/make_lora_fixture.py): one fits a
# single RNode frame, the other needs two. The peer radio puts them on the air
# as an RNode would; sdkconfig.qemu sets the box to the same channel.
ANNOUNCES = json.loads((Path(__file__).parent / "lora_announces.json").read_text())["announces"]


def lora_peer(sim):
    return RNodePeer(sim.board.air, 915_000_000, 7, 250_000, 5, seed=5)


def status(sim):
    url = f"http://127.0.0.1:{sim.http_port}/status"
    for _ in range(50):
        try:
            return json.loads(urllib.request.urlopen(url, timeout=3).read())
        except OSError:
            time.sleep(0.2)
    raise AssertionError("status page never answered")


def test_announces_heard_on_lora_go_back_out_as_transport(make_sim):
    sim = make_sim()
    boot(sim)
    sim.wait_for(r"rns: RNS LORA up freq=915000000 bw=250000 sf=7 cr=5 dbm=\S+ bitrate=\d+ preamble=\d+",
                 timeout=120)
    ident = sim.wait_for(r"rns: RNS NODE identity=([0-9a-f]{32})", timeout=120).group(1)
    sim.wait_for(r"rns: RNS NODE up", timeout=120)
    peer = lora_peer(sim)
    for a in ANNOUNCES:
        raw = bytes.fromhex(a["raw"])
        mark = sim.mark()
        peer.send(raw)
        sim.wait_for(rf"rns: RNS LORA rx len={len(raw)} ", timeout=10, since=mark)
        deadline, out = time.monotonic() + 20, None
        while out is None and time.monotonic() < deadline:
            for pkt in peer.poll():
                if len(pkt) > 34 and pkt[18:34].hex() == a["dest"]:
                    out = pkt
            time.sleep(0.05)
        assert out is not None, f"{a['name']} announce was never rebroadcast on LoRa"
        assert out[0] & 0x40 and out[0] & 0x03 == 1       # HEADER_2, an announce
        assert out[1] == 1                                # one hop: the box's
        assert out[2:18].hex() == ident                   # sent on as the box's transport
        assert out[18:] == raw[2:]                        # destination, context, announce: untouched
    assert sim.board.radio.errors == []                   # never sent with the front end on receive
    frames = [s["frame"] for s in sim.board.radio.sent]
    assert any(len(f) == 255 for f in frames)             # the long one did go out split
    assert sim.board.radio.fe_mode == 1                   # and it went back to listening
    s = status(sim)["lora"]
    assert s["on"] and s["rx_packets"] == 2 and s["crc_errors"] == 0
    assert s["tx_packets"] >= 2 and s["rssi"] == -45


# ---- Meshtastic -----------------------------------------------------------------
# The box visits Meshtastic's US LongFast channel (the Kconfig defaults) and
# counts who it hears there; the test option shortens the visits to 3 s every
# 10 s. Reticulum must still work afterwards, on its own channel.

def test_hears_meshtastic_on_a_visit_and_returns_to_reticulum(make_sim):
    sim = make_sim()
    sim.board.test.options = sim.board.test.MESHT_SOON
    boot(sim)
    sim.wait_for(r"gw: TEST meshtastic visits 3 s every 10 s", timeout=120)
    sim.wait_for(r"rns: RNS LORA meshtastic visits 3s every 10s freq=906875000 bw=250000 sf=11 cr=5", timeout=120)
    sim.wait_for(r"rns: RNS NODE up", timeout=120)
    near, far = MeshtasticPeer(sim.board.air, 0x1A2B3C4D), MeshtasticPeer(sim.board.air, 0x5E6F7081)
    mark = sim.mark()
    sim.wait_for(r"rns: RNS LORA meshtastic listening", timeout=30, since=mark)
    end = near.send()
    while time.monotonic() < end + 0.05:
        time.sleep(0.02)
    far.send(sender=0x99887766, hop_limit=1, hop_start=3)    # someone two hops out, relayed by far
    sim.wait_for(r"rns: RNS LORA meshtastic back: 2 packets, 0 copies, 0 damaged; 2 nodes in the last hour, 1 direct",
                 timeout=30, since=mark)
    assert sim.board.radio.freq_hz == 915_000_000 and sim.board.radio.sf == 7
    time.sleep(11)                                           # the status page publishes every 10 s at most
    m = status(sim)["meshtastic"]
    assert m["listening"] and m["visits"] >= 1 and m["packets"] == 2 and m["nodes_last_hour"] == 2
    assert m["in_range_last_hour"] == 1 and m["best_rssi"] == -45 and 0 <= m["last_heard_s"] < 60
    # and Reticulum hears its own channel again, between visits
    mark = sim.mark()
    sim.wait_for(r"rns: RNS LORA meshtastic back", timeout=30, since=mark)
    raw = bytes.fromhex(ANNOUNCES[0]["raw"])
    lora_peer(sim).send(raw)
    sim.wait_for(rf"rns: RNS LORA rx len={len(raw)} ", timeout=10, since=mark)
    assert sim.board.radio.errors == []

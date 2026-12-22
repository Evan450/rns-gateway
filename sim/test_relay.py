# test_relay.py - the relay profile on the emulated box: WiFi off when nobody uses the booth.
# Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
"""The rules themselves are tested on the PC (firmware/test/host/test_relay.py).
This is the firmware around them. The emulator has no WiFi to switch off, so the
box drops everything that comes in over Ethernet instead. The test option makes
it eager: off after 10 s of quiet."""
from __future__ import annotations

import http.client
import json
import re
import time

import pytest

from boardsim import Sim
from devices import Board
from test_visitors import Visitor


@pytest.fixture
def sim(tmp_path):
    board = Board()
    board.test.options = board.test.RELAY
    with Sim(tmp_path, board) as s:
        s.wait_for(r"gw: NET ip=", timeout=120)
        s.wait_for(r"rns: RNS NODE up", timeout=120)
        yield s


def get(sim, path="/", timeout=3):
    """The status code, or None if the box can't be reached."""
    c = http.client.HTTPConnection("127.0.0.1", sim.http_port, timeout=timeout)
    try:
        c.request("GET", path)
        r = c.getresponse()
        return r.status, r.read()
    except (OSError, http.client.HTTPException):
        return None
    finally:
        c.close()


def until_served(sim, seconds=15):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        got = get(sim)
        if got:
            return got[0]
        time.sleep(0.3)
    raise AssertionError("the box never answered again")


def press(sim):
    sim.set(button=True)
    time.sleep(0.2)
    sim.set(button=False)


def test_wifi_sleeps_when_quiet_and_the_button_wakes_it(sim):
    assert until_served(sim) == 200
    sim.wait_for(r"gw: WIFI off after 1[0-2] s quiet \(preset\)", timeout=30)
    assert get(sim) is None
    mark = sim.mark()
    press(sim)
    sim.wait_for(r"gw: WIFI on", since=mark, timeout=3)
    assert until_served(sim) == 200
    net = json.loads(get(sim, "/status")[1])["net"]
    assert (net["profile"], net["wifi_offs"]) == ("relay", 1)


def test_a_visitor_with_the_page_open_keeps_it_up(sim):
    until_served(sim)
    v = Visitor(sim)
    mark = sim.mark()
    sim.wait_for(r"rns: RNS BOOTH open n=1", timeout=10)
    time.sleep(15)                      # quiet, waiting for a reply
    assert not any(re.search(r"WIFI off", l) for _, l in sim.lines[mark:])
    v.close()
    sim.wait_for(r"gw: WIFI off", since=mark, timeout=30)


def test_probes_from_a_phone_in_a_pocket_dont_keep_it_up(sim):
    until_served(sim)
    end = time.monotonic() + 30
    while time.monotonic() < end:
        got = get(sim, "/generate_204", timeout=1)
        if got is None:
            break
        assert got[0] == 302
        time.sleep(1)
    sim.wait_for(r"gw: WIFI off", timeout=1)


def test_what_it_learned_survives_switching_off(sim):
    until_served(sim)
    sim.wait_for(r"gw: WIFI off", timeout=30)
    press(sim)                          # ends the quiet spell: one lesson
    sim.wait_for(r"gw: WIFI on", timeout=3)
    sim.set(switch_on=False)
    sim.wait_for(r"gw: SHUTDOWN safe", timeout=10)
    mark = sim.mark()
    time.sleep(1)
    sim.set(switch_on=True)
    sim.wait_for(r"gw: WIFI quiet spells learned from so far: 1", since=mark, timeout=60)

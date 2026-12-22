# test_relay.py - when the booth's WiFi is up in the relay profile (gw_relay.c), on the PC.
# Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
import random

import pytest

S = 1000
MIN = 60 * S
HOLD = 3 * MIN
WRAP = 1 << 32
CLOCK_UNKNOWN = 6 * 2          # gw_opt_context(-1, battery ok)


class Relay:
    """Feeds the policy once a second, as the firmware's task does."""

    def __init__(self, lib, now=0, miss_j=50.0):
        self.lib, self.now = lib, now
        lib.host_relay_init(0.28, 1.7, miss_j, 3.0, HOLD, now % WRAP)

    def feed(self, in_use=False, press=False, low=False):
        return bool(self.lib.host_relay_feed(self.now % WRAP, in_use, press, -1, low))

    def run(self, seconds, step=1, **kw):
        """Returns how many of those seconds WiFi was up."""
        up = 0
        for _ in range(int(seconds / step)):
            self.now += step * S
            up += step * self.feed(**kw)
        return up


@pytest.fixture
def relay(core_lib):
    return lambda **kw: Relay(core_lib, **kw)


def test_up_after_switch_on_then_off_when_nobody_comes(relay):
    r = relay()
    up = r.run(3600)
    assert 179 <= up <= 181              # the break-even preset for these costs, 3 minutes
    assert not r.feed()


def test_never_goes_off_under_a_visitor(relay):
    r = relay()
    assert r.run(5 * 3600, in_use=True) == 5 * 3600
    assert r.run(170) == 170             # nor right after they leave
    assert r.run(3600) < 15


def test_the_button_brings_it_back_and_gives_time_to_join(relay):
    r = relay(miss_j=1.0)                # so eager to save that the preset is 10 s
    r.run(3600)
    assert not r.feed()
    assert r.feed(press=True)            # at once
    assert r.run(175) == 175             # finding the network takes longer than 10 s
    assert r.run(60) < 10                # but nobody came
    assert r.feed(press=True)
    assert r.run(20) == 20
    assert r.run(600, in_use=True) == 600


def test_a_press_is_one_visit_to_the_learner_not_two(relay, core_lib):
    """The seconds between the press and the join aren't a quiet spell: counting
    them would teach it that visitors come back within half a minute."""
    r = relay()
    r.run(3600)
    assert core_lib.host_relay_gaps(CLOCK_UNKNOWN) == 0
    r.feed(press=True)
    assert core_lib.host_relay_gaps(CLOCK_UNKNOWN) == 1
    r.run(25)
    r.run(300, in_use=True)
    assert core_lib.host_relay_gaps(CLOCK_UNKNOWN) == 1


def test_pauses_while_someone_loads_the_page_teach_nothing(relay, core_lib):
    """Shorter than the shortest timeout, they cost every timeout the same. Counted,
    one visitor would fill the ten lessons it wants before trusting itself."""
    r = relay()
    r.run(200)
    for _ in range(20):
        r.run(4)
        r.feed(in_use=True)
    assert core_lib.host_relay_gaps(CLOCK_UNKNOWN) <= 1      # the wait before the first of them
    r.run(12)
    r.feed(in_use=True)
    assert core_lib.host_relay_gaps(CLOCK_UNKNOWN) == 2


def test_low_battery_switches_off_sooner(relay):
    r = relay()
    r.run(HOLD // S, in_use=True)
    assert 55 <= r.run(3600, low=True) <= 65


def test_it_learns_a_quiet_site(relay, core_lib):
    """Visitors hours apart: waiting for the next one is wasted, so it learns to
    go off sooner than the preset."""
    r = relay(miss_j=10.0)
    first = None
    for _ in range(40):
        r.run(4 * 3600, step=10)
        first = first or core_lib.host_relay_timeout()
        r.feed(press=True)
        r.run(300, in_use=True)
    r.run(HOLD // S + 60)
    assert first == 30 * S and core_lib.host_relay_timeout() == 10 * S


def test_the_clock_wrapping_changes_nothing(relay):
    r = relay(now=WRAP - 90 * S)
    assert 179 <= r.run(3600) <= 181
    assert r.feed(press=True)


def test_months_of_quiet_neither_switch_it_on_nor_break_it(relay):
    r = relay()
    r.run(3600)
    for _ in range(120 * 24):            # 120 days, over two wraps, an hour at a time
        r.now += 3600 * S
        assert not r.feed()
    assert r.feed(press=True)


def test_whatever_happens_a_visitor_never_finds_it_off(relay):
    rnd = random.Random(5)
    r = relay()
    for _ in range(20_000):
        r.now += rnd.choice((1, 1, 1, 20, 400)) * S
        in_use, press = rnd.random() < 0.3, rnd.random() < 0.02
        assert r.feed(in_use=in_use, press=press) or not (in_use or press)

# test_core.py - gw_core against the simulated board, on the PC.
# Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
import ctypes

import pytest

# gw_power_state_t / gw_power_event_t, as in gw_power.h
NO_CONTROLLER, RUNNING, SHUTTING_DOWN, RELEASED = range(4)
EV_NONE, EV_HOLDING, EV_SHUTDOWN, EV_RELEASED, EV_RESTART, EV_RESTORED = range(6)
OFF, ON, SLOW, FAST, BLIP = range(5)
NACK, BAD = -1, -3


def run_polls(rig, n, step=0.2):
    """Poll n times, 200 ms apart, returning the events in order."""
    evs = []
    for _ in range(n):
        rig.t += step
        evs.append(rig.lib.host_power_poll(rig.ms()))
    return evs


# --- power switch and safe shutdown -------------------------------------------

def test_start_takes_the_hold(rig):
    rig.power_init(lambda ms: True)
    assert rig.lib.host_power_start(0) == EV_HOLDING
    assert rig.lib.host_power_state() == RUNNING
    assert rig.board.hold
    # latch high before the pin turns into an output: never a moment driving low
    writes = rig.board.io.writes
    first_latch = next(i for i, (reg, v) in enumerate(writes) if reg == 1 and v & 0x02)
    first_dir = next(i for i, (reg, v) in enumerate(writes) if reg == 3 and not v & 0x02)
    assert first_latch < first_dir
    # and nothing else became an output: charging stays on, the card stays off
    assert not rig.board.chg_off and not rig.board.card_power


def test_switch_off_waits_for_safe_then_drops_the_hold(rig):
    calls = []
    rig.power_init(lambda ms: calls.append(ms) or len(calls) >= 3)
    rig.lib.host_power_start(0)
    rig.board.switch_on = False
    evs = run_polls(rig, 6)
    assert evs[:2] == [EV_NONE, EV_SHUTDOWN]       # two readings: debounced
    assert evs[2:5] == [EV_NONE, EV_NONE, EV_RELEASED]
    assert calls == [200, 400, 600]                 # ms since the switch was seen off
    assert not rig.board.hold and not rig.board.powered


def test_a_single_off_reading_is_ignored(rig):
    rig.power_init(lambda ms: True)
    rig.lib.host_power_start(0)
    rig.board.switch_on = False
    run_polls(rig, 1)
    rig.board.switch_on = True
    assert run_polls(rig, 5) == [EV_NONE] * 5
    assert rig.lib.host_power_state() == RUNNING and rig.board.hold


def test_prepare_that_never_finishes_is_cut_off_at_the_timeout(rig):
    rig.power_init(lambda ms: False, timeout_ms=2000)
    rig.lib.host_power_start(0)
    rig.board.switch_on = False
    evs = run_polls(rig, 13)
    assert EV_RELEASED in evs
    released_at = 200 * (evs.index(EV_RELEASED) + 1)
    assert 2000 + 400 <= released_at <= 2000 + 600   # 2 s after the debounced off
    assert not rig.board.powered


def test_reboot_with_the_switch_off_finishes_the_shutdown(rig):
    # A watchdog reset mid-shutdown: the expander kept its latch, so we are
    # still powered, and the switch already reads off.
    rig.power_init(lambda ms: True)
    rig.lib.host_power_start(0)
    rig.board.switch_on = False
    rig.power_init(lambda ms: True)                # the firmware boots again
    assert rig.lib.host_power_start(rig.ms()) == EV_SHUTDOWN
    assert run_polls(rig, 1) == [EV_RELEASED]
    assert not rig.board.powered


def test_a_reset_expander_gets_its_hold_back(rig):
    rig.power_init(lambda ms: True)
    rig.lib.host_power_start(0)
    rig.board.io.reset()                           # rail glitch: all inputs, hold gone
    assert not rig.board.hold
    assert run_polls(rig, 1) == [EV_RESTORED]
    assert rig.board.hold and rig.lib.host_power_restores() == 1


CHG_OFF, STAT1, STAT2, SD_EN, SD_CDN, HOLD = 0x04, 0x08, 0x10, 0x20, 0x40, 0x02


def test_other_pins_on_the_expander_leave_the_hold_alone(rig):
    # Carrier rev B shares the chip: charge-off and the card's power are set
    # through masked writes that must never touch the hold, or each other.
    rig.power_init(lambda ms: True)
    rig.lib.host_power_start(0)
    assert rig.lib.host_power_set_outputs(SD_EN, SD_EN) == 0
    assert rig.board.card_power and rig.board.hold and not rig.board.chg_off
    assert rig.lib.host_power_set_outputs(CHG_OFF, CHG_OFF) == 0
    assert rig.board.chg_off and rig.board.card_power and rig.board.hold
    assert rig.lib.host_power_set_outputs(SD_EN, 0) == 0
    assert not rig.board.card_power and rig.board.chg_off and rig.board.hold
    assert rig.lib.host_power_release_outputs(CHG_OFF) == 0
    assert not rig.board.chg_off and rig.board.hold


def test_only_the_handshake_moves_the_hold(rig):
    rig.power_init(lambda ms: True)
    rig.lib.host_power_start(0)
    assert rig.lib.host_power_set_outputs(HOLD, 0) == BAD
    assert rig.lib.host_power_release_outputs(HOLD) == BAD
    assert rig.board.hold


def test_a_glitch_puts_charge_off_and_the_card_back_too(rig):
    rig.power_init(lambda ms: True)
    rig.lib.host_power_start(0)
    rig.lib.host_power_set_outputs(SD_EN | CHG_OFF, SD_EN | CHG_OFF)
    rig.board.io.reset()
    assert not rig.board.card_power and not rig.board.chg_off
    assert run_polls(rig, 1) == [EV_RESTORED]
    assert rig.board.hold and rig.board.card_power and rig.board.chg_off


def test_dropping_the_hold_keeps_the_other_outputs(rig):
    rig.power_init(lambda ms: True)
    rig.lib.host_power_start(0)
    rig.lib.host_power_set_outputs(CHG_OFF, CHG_OFF)
    rig.board.usb = True                            # stays alive after the release
    rig.board.switch_on = False
    assert EV_RELEASED in run_polls(rig, 4)
    assert not rig.board.hold and rig.board.chg_off


def test_inputs_carry_the_charger_and_the_card(rig):
    rig.power_init(lambda ms: True)
    rig.lib.host_power_start(0)
    pins = rig.lib.host_power_read_inputs()
    assert pins & STAT1 and pins & STAT2 and pins & SD_CDN     # idle charger, no card
    rig.board.stat1_high = False
    rig.board.card_in = True
    pins = rig.lib.host_power_read_inputs()
    assert not pins & STAT1 and pins & STAT2 and not pins & SD_CDN


def test_missing_controller_then_found(rig):
    rig.board.rail_on = False                      # the carrier's cable isn't in yet
    rig.power_init(lambda ms: True)
    assert rig.lib.host_power_start(0) == EV_NONE
    assert rig.lib.host_power_state() == NO_CONTROLLER
    assert run_polls(rig, 2) == [EV_NONE, EV_NONE]
    rig.board.rail_on = True
    assert run_polls(rig, 1) == [EV_HOLDING]
    assert rig.board.hold


def test_switch_back_on_mid_shutdown_finishes_then_restarts(rig):
    done = {"ok": False}
    rig.power_init(lambda ms: done["ok"])
    rig.lib.host_power_start(0)
    rig.board.switch_on = False
    run_polls(rig, 2)
    rig.board.switch_on = True                     # changed their mind
    assert run_polls(rig, 2) == [EV_NONE, EV_NONE]
    done["ok"] = True
    assert run_polls(rig, 1) == [EV_RELEASED]      # the switch keeps it powered
    assert rig.board.powered
    assert run_polls(rig, 2) == [EV_NONE, EV_RESTART]


def test_on_usb_with_the_switch_off_it_stays_halted(rig):
    rig.board.usb = True
    rig.power_init(lambda ms: True)
    rig.lib.host_power_start(0)
    rig.board.switch_on = False
    evs = run_polls(rig, 3)
    assert evs[-1] == EV_RELEASED and rig.board.powered
    assert run_polls(rig, 20) == [EV_NONE] * 20    # no restart loop
    assert rig.lib.host_power_state() == RELEASED


# --- lights and button --------------------------------------------------------

def test_lights_start_dark_without_a_flash(rig):
    rig.lib.host_lights_init()
    assert rig.lib.host_lights_start() == 0
    w = rig.board.lights.writes
    assert w.index((1, 0xFF)) < w.index((3, 0xF0))
    assert rig.board.lit() == [False] * 4


def test_light_modes_on_the_real_pins(rig):
    lib = rig.lib
    lib.host_lights_init()
    lib.host_lights_set(0, ON)
    lib.host_lights_set(2, SLOW)
    lib.host_lights_set(3, FAST)
    lib.host_lights_update(0)
    assert rig.board.lit() == [True, False, True, True]
    lib.host_lights_update(600)                    # slow off at 500-999; fast on at 500-624
    assert rig.board.lit() == [True, False, False, True]
    lib.host_lights_update(700)                    # fast off at 625-749
    assert rig.board.lit() == [True, False, False, False]


def test_lights_that_stay_for_days_are_nearly_always_dark(rig):
    """8.7 mA each while lit, and the box runs on 75 mA with its WiFi off."""
    lib = rig.lib
    for mode, most in ((BLIP, 0.1), (SLOW, 1.0)):   # mA on average
        lib.host_lights_init()
        lib.host_lights_set(0, mode)
        lit = sum(lib.host_lights_lit(t) for t in range(20_000))
        assert 0 < 8.7 * lit / 20_000 <= most


def test_the_ui_task_never_sleeps_through_a_light_change(rig):
    lib = rig.lib
    lib.host_lights_init()
    for which, mode in enumerate((BLIP, OFF, SLOW, FAST)):
        lib.host_lights_set(which, mode)
    lib.host_lights_flash(1, 0, 333)
    lib.host_lights_flash(0, 0, 4010)      # ends inside a blip, so Power goes off with the blip
    t = 0
    while t < 9000:
        step = lib.host_lights_next(t, 500)
        assert 1 <= step <= 500
        assert {lib.host_lights_lit(u) for u in range(t, t + step)} == {lib.host_lights_lit(t)}
        t += step
    lib.host_lights_init()
    assert lib.host_lights_next(0, 500) == 500   # nothing to do: as long as it may


def test_activity_flash_and_no_redundant_writes(rig):
    lib = rig.lib
    lib.host_lights_init()
    lib.host_lights_update(0)
    n = len(rig.board.lights.writes)
    lib.host_lights_update(10)
    assert len(rig.board.lights.writes) == n       # nothing changed, nothing written
    lib.host_lights_flash(1, 20, 60)
    lib.host_lights_update(20)
    assert rig.board.lit()[1]
    lib.host_lights_update(79)
    assert rig.board.lit()[1]
    lib.host_lights_update(80)
    assert not rig.board.lit()[1]


def test_lights_board_plugged_in_late(rig):
    lib = rig.lib
    del rig.board.devices[0x20]
    lib.host_lights_init()
    lib.host_lights_set(0, ON)
    assert lib.host_lights_update(0) == NACK
    rig.board.devices[0x20] = rig.board.lights
    assert lib.host_lights_update(25) == 0
    assert rig.board.lit()[0]


def test_button_debounce(rig):
    lib = rig.lib
    lib.host_lights_init()
    lib.host_lights_start()
    seq = [0, 1, 0, 0, 1, 1, 1, 1, 0, 0, 0, 1, 1, 0, 0]   # raw samples, 25 ms apart
    got = []
    for s in seq:
        rig.board.button = bool(s)
        got.append(lib.host_button_poll())
    assert got.count(1) == 2                       # the lone blip at index 1 doesn't count
    assert got.index(1) == 5
    assert lib.host_button_presses() == 2


# --- INA228 ---------------------------------------------------------------------

def read_ina(lib):
    buf = (ctypes.c_float * 7)()
    assert lib.host_ina_read(buf) == 0
    return dict(zip(("v", "vsh", "i", "p", "e", "q", "t"), buf))


def test_ina228_calibration_and_readings(rig):
    lib = rig.lib
    assert lib.host_ina_start(0.1, 1.0) == 0
    assert lib.host_ina_shunt_cal() == 2500
    rig.board.vbat, rig.board.current_a, rig.board.die_c = 3.912, 0.0852, 31.5
    rig.t += 0.21                                  # the first set of readings
    r = read_ina(lib)
    assert r["v"] == pytest.approx(3.912, abs=200e-6)
    assert r["i"] == pytest.approx(0.0852, abs=2e-6)
    assert r["vsh"] == pytest.approx(0.00852, abs=1e-6)
    assert r["p"] == pytest.approx(3.912 * 0.0852, rel=1e-4)
    assert r["t"] == pytest.approx(31.5, abs=0.01)


def test_ina228_charge_and_energy_accumulate(rig):
    lib = rig.lib
    lib.host_ina_start(0.1, 1.0)
    rig.board.vbat, rig.board.current_a = 4.0, 0.1
    read_ina(lib)
    rig.t += 3600                                  # an hour at 100 mA
    r = read_ina(lib)
    assert r["q"] == pytest.approx(360.0, rel=1e-3)    # coulombs = 100 mAh
    assert r["e"] == pytest.approx(1440.0, rel=1e-3)   # joules = 0.4 Wh
    rig.board.current_a = -0.05                    # current reversed
    rig.t += 3600
    r = read_ina(lib)
    assert r["i"] == pytest.approx(-0.05, abs=2e-6)
    assert r["q"] == pytest.approx(180.0, rel=1e-3)


def test_ina228_says_when_its_first_readings_are_in(rig):
    lib = rig.lib
    lib.host_ina_start(0.1, 1.0)
    assert lib.host_ina_fresh() == 0
    rig.t += 0.19                                  # 64 x 3 x 1052 us = 202 ms
    assert lib.host_ina_fresh() == 0
    rig.t += 0.02
    assert lib.host_ina_fresh() == 1
    assert read_ina(lib)["v"] == pytest.approx(rig.board.vbat, abs=200e-6)
    assert lib.host_ina_fresh() == 0               # asking clears it until the next set


def test_ina228_started_again_doesnt_pass_off_old_readings(rig):
    # It keeps its power while the ESP32 sleeps, and its registers with it.
    lib = rig.lib
    lib.host_ina_start(0.1, 1.0)
    rig.board.vbat = 3.1
    rig.t += 0.3
    assert read_ina(lib)["v"] == pytest.approx(3.1, abs=200e-6)
    assert lib.host_ina_shutdown() == 0
    assert not rig.board.ina.converting
    rig.t += 600
    rig.board.vbat = 3.7                           # the sun came out
    lib.host_ina_start(0.1, 1.0)
    assert lib.host_ina_fresh() == 0 and read_ina(lib)["v"] == pytest.approx(3.1, abs=200e-6)
    rig.t += 0.21
    assert lib.host_ina_fresh() == 1 and read_ina(lib)["v"] == pytest.approx(3.7, abs=200e-6)


def test_ina228_refuses_a_chip_that_isnt_one(rig):
    rig.board.ina.regs16[0x3F] = 0x2271            # an INA229-ish die ID
    assert rig.lib.host_ina_start(0.1, 1.0) == BAD


def test_ina228_absent(rig):
    del rig.board.devices[0x40]
    assert rig.lib.host_ina_start(0.1, 1.0) == NACK


# --- the low-battery guard --------------------------------------------------------

def feed(lib, *readings):
    return [bool(lib.host_lowbatt_feed(1, v, i)) for v, i in readings]


def test_lowbatt_stops_on_a_flat_cell_not_on_a_dip(rig):
    lib = rig.lib
    lib.host_lowbatt_reset()
    assert feed(lib, (3.19, .1), (3.19, .1)) == [False, False]
    assert feed(lib, (3.30, .1), (3.10, .5), (3.10, .5)) == [False, False, False]   # a dip starts over
    assert feed(lib, (3.19, .1)) == [True]
    lib.host_lowbatt_reset()
    assert not any(feed(lib, *[(3.21, .1)] * 20))


def test_lowbatt_leaves_a_box_on_usb_or_without_a_reading_alone(rig):
    lib = rig.lib
    lib.host_lowbatt_reset()
    assert not any(feed(lib, *[(3.0, -0.4)] * 5))          # the Heltec's USB charger feeds the cell
    assert not any(feed(lib, *[(3.0, 0.0)] * 5))
    assert not any(feed(lib, *[(0.1, 0.1)] * 5))           # that isn't a cell
    assert not any(lib.host_lowbatt_feed(0, 0.0, 0.0) for _ in range(5))
    assert lib.host_lowbatt_may_start(0, 0.0, 0.0, 1)
    assert lib.host_lowbatt_may_start(1, 3.0, -0.4, 1)


def test_lowbatt_starts_again_only_once_the_cell_has_recovered(rig):
    lib = rig.lib
    assert lib.host_lowbatt_may_start(1, 3.25, .05, 0)     # an ordinary boot on a low cell
    assert not lib.host_lowbatt_may_start(1, 3.15, .05, 0)
    assert not lib.host_lowbatt_may_start(1, 3.25, .05, 1)   # sprang back when the load went
    assert not lib.host_lowbatt_may_start(1, 3.49, .05, 1)
    assert lib.host_lowbatt_may_start(1, 3.51, .05, 1)


def test_lowbatt_stops_well_above_where_the_charger_gives_up(rig):
    # The BQ24650 only trickles 100 mA below VFB = 1.55 V, for 30 minutes (SLUSA75B).
    import importlib.util
    import sys
    from pathlib import Path
    tools = Path(__file__).resolve().parents[3] / "hardware"
    sys.path.insert(0, str(tools / "tools"))
    from spice import value
    spec = importlib.util.spec_from_file_location("carrier_design", tools / "carrier" / "design.py")
    mod = sys.modules[spec.name] = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    r = {p.ref: p.value for p in mod.PARTS if p.ref in ("R8", "R9")}
    gives_up = 1.55 * (1 + value(r["R8"]) / value(r["R9"]))
    assert gives_up == pytest.approx(3.03, abs=0.01)
    lib = rig.lib
    lib.host_lowbatt_reset()
    assert feed(lib, *[(gives_up + 0.15, .1)] * 3)[-1]


def test_letting_go_of_the_hold_leaves_the_switch_in_charge(rig):
    rig.power_init(lambda ms: True)
    rig.lib.host_power_start(0)
    assert rig.lib.host_power_let_go() == 0
    assert not rig.board.hold and rig.board.powered
    rig.board.switch_on = False                    # nobody awake to shut down
    assert not rig.board.powered


# --- charger status and the Battery light ----------------------------------------

def test_charge_decode_matches_the_datasheet(rig):
    lib = rig.lib
    IDLE, CHARGING, DONE, INVALID = range(4)
    assert lib.host_charge_decode(0, 1) == CHARGING
    assert lib.host_charge_decode(1, 0) == DONE
    assert lib.host_charge_decode(1, 1) == IDLE
    assert lib.host_charge_decode(0, 0) == INVALID


def test_battery_light_policy(rig):
    lib = rig.lib
    IDLE, CHARGING, DONE = 0, 1, 2
    assert lib.host_battery_light(CHARGING, 1, 3.2) == ON     # charging wins over low
    assert lib.host_battery_light(IDLE, 1, 3.39) == SLOW
    assert lib.host_battery_light(IDLE, 1, 3.41) == OFF
    assert lib.host_battery_light(DONE, 0, 0.0) == OFF

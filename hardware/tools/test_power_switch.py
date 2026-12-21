# Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
"""The carrier's power switch, simulated in ngspice from design.py's own values.

Every model is set to the worst figure its datasheet allows, not the typical
one, because a box that turns itself back on in the sun only has to do it once:

  BAT54C  ST BAT54 series: reverse leakage 1 uA at 25 C and 100 uA at 100 C (max)
  AO3400A off-state drain leakage 1 uA at 25 C, 5 uA at 55 C (max)
  AO3401A threshold -0.5 V (min), rated on-resistance from -2.5 V of gate drive
  TCA9534 input low below 0.2 x VCC and high above 0.7 x VCC, leakage 1 uA (max)

The simulation needs the ngspice that KiCad ships, and is skipped without it.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from spice import Spice, find_ngspice, value  # noqa: E402

needs_spice = pytest.mark.skipif(find_ngspice() is None, reason="KiCad's ngspice isn't installed")

HOT = 60.0          # C, inside a sealed box in summer sun
VTH_MIN = 0.5       # V: Q6 may start to conduct at this much gate drive
FULL, FLAT = 4.2, 3.0


@pytest.fixture(scope="module")
def parts():
    spec = importlib.util.spec_from_file_location("carrier_design", HERE.parent / "carrier" / "design.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod      # dataclasses look their module up by name
    spec.loader.exec_module(mod)
    return {p.ref: p for p in mod.PARTS}


def net(parts, ref, pin):
    return dict(parts[ref].pins).get(pin)


def switch(parts, *, vbat, v33, sw_on, hold, temp):
    """The switch network round Q6's gate: R20, R21, R22, D4, SW2 and Q7."""
    r20, r21, r22 = (value(parts[r].value) for r in ("R20", "R21", "R22"))
    q7_leak = 1e-6 * 5 ** ((temp - 25) / 30)
    return [f"VB vbat 0 {vbat}", f"V33 v33 0 {v33}",
            f"R20 swn vbat {r20}", f"R22 gate vbat {r22}", f"R21 sense v33 {r21}",
            "D4A gate swn BAT54", "D4B sense swn BAT54",
            f"RSW swn 0 {0.1 if sw_on else 1e12}",
            f"RQ7 gate 0 {0.05 if hold else 1e12}", f"IQ7 gate 0 {0 if hold else q7_leak}",
            ".model BAT54 D(IS=1u N=1.05 RS=5 EG=0.53 XTI=2 BV=40 TNOM=25)"]


@needs_spice
@pytest.mark.parametrize("temp", [25.0, 45.0, HOT])
def test_a_box_switched_off_stays_off_when_hot(parts, temp):
    v = Spice().op(switch(parts, vbat=FULL, v33=0, sw_on=False, hold=False, temp=temp), temp)
    drive = FULL - v["gate"]
    assert drive < VTH_MIN, f"{drive:.2f} V of gate drive on Q6 at {temp:.0f} C with the box off"


@needs_spice
@pytest.mark.parametrize("sw_on,hold", [(True, False), (False, True)])
@pytest.mark.parametrize("temp", [-30.0, 25.0, HOT])
def test_q6_is_fully_on_from_a_flat_cell(parts, sw_on, hold, temp):
    v = Spice().op(switch(parts, vbat=FLAT, v33=3.0, sw_on=sw_on, hold=hold, temp=temp), temp)
    assert FLAT - v["gate"] >= 2.5


@needs_spice
@pytest.mark.parametrize("temp", [-30.0, 25.0, HOT])
def test_u4_reads_the_switch_right_both_ways(parts, temp):
    vcc = 3.3
    on = Spice().op(switch(parts, vbat=FULL, v33=vcc, sw_on=True, hold=True, temp=temp)
                    + ["IU4 0 sense 1u"], temp)
    assert on["sense"] < 0.2 * vcc
    # Off but still held: the shutdown depends on reading this one.
    off = Spice().op(switch(parts, vbat=FLAT, v33=vcc, sw_on=False, hold=True, temp=temp)
                     + ["IU4 sense 0 1u"], temp)
    assert off["sense"] > 0.7 * vcc


@needs_spice
def test_dropping_the_hold_cuts_the_power_within_a_millisecond(parts):
    r22 = value(parts["R22"].value)
    v = Spice().tran([f"VB vbat 0 {FULL}", f"R22 gate vbat {r22}", "CG gate vbat 780p IC=4.2"],
                     step=1e-6, stop=2e-3)
    t_off = next(t for t, g in zip(v["time"], v["gate"]) if FULL - g < VTH_MIN)
    assert t_off < 1e-3


@needs_spice
def test_the_switch_costs_little_while_the_box_runs(parts):
    v = Spice().op(switch(parts, vbat=FULL, v33=3.3, sw_on=True, hold=True, temp=25), 25)
    assert -v["vb#branch"] - v["v33#branch"] < 250e-6      # the Heltec's radio alone takes 75 mA


def test_the_hold_is_powered_from_the_heltecs_always_on_supply(parts):
    """GNSS pin 7 is switched by a Heltec GPIO with a 10k pull-up to "off" (R21
    on Heltec's V4.2 and V4.3 schematics), so it drops whenever the ESP32
    resets, and U4 would forget it was holding the power on. Pin 6 doesn't."""
    supply = net(parts, "J3", "6")
    assert supply
    assert net(parts, "U4", "VDD") == net(parts, "U3", "VS") == net(parts, "J4", "1") == supply
    assert net(parts, "J3", "7") is None

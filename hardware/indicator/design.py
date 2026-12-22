# design.py - the indicator board's circuit: four status lights and the booth button.
# Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
"""The single source of truth for the indicator board's circuit.

tools/gen_schematic.py turns this into indicator.kicad_sch. The board sits on
the underside of the case lid, the face people walk up to: four LEDs shine
through thin windows in the lid, and the booth button presses through a TPU
boot. It joins the carrier's I2C bus through one keyed cable (carrier J4), so it
needs no Heltec pins, all of which are already in use.

An I2C port expander drives everything. Its pins power up as inputs, so until
the firmware sets them every light is off and the button reads high: an
unconfigured board does nothing rather than something wrong.
"""
from __future__ import annotations

from dataclasses import dataclass, field

TITLE = "rns-gateway indicator board"

R0603 = "Resistor_SMD:R_0603_1608Metric"
C0603 = "Capacitor_SMD:C_0603_1608Metric"
LED0603 = "LED_SMD:LED_0603_1608Metric"


@dataclass
class Part:
    ref: str
    lib: str
    value: str
    footprint: str
    pins: list[tuple[str, str]]
    note: str = ""
    mpn: str = ""
    verify: str = ""
    extra: dict = field(default_factory=dict)


def R(ref, value, a, b, note=""):
    return Part(ref, "Device:R", value, R0603, [("1", a), ("2", b)], note)


# The lights, in the order they sit on the lid, left to right. Colours are the
# low-voltage kind (AlInGaP/GaP, about 2.0 V) so 3.3 V drives them with room to
# spare; blue, white and true green need about 3 V and would barely light.
# Position and the printed label say what each one means, not colour alone.
LIGHTS = [
    ("D1", "Power", "green 570 nm", "a blip every 4 s: running. On: the same, for 10 s after switching on or pressing the button. Fast blink: shutting down after the power switch went off."),
    ("D2", "Activity", "yellow 590 nm", "flashes on every LoRa packet and whenever someone uses the booth."),
    ("D3", "Battery", "orange 605 nm", "on: charging. Blink every second: battery low. Off: neither."),
    ("D4", "Fault", "red 630 nm", "blink every second: something needs attention (cold lockout, radio error, failed check)."),
]

PARTS: list[Part] = [
    Part("J1", "Connector_Generic_MountingPin:Conn_01x04_MountingPin", "From carrier J4",
         "Connector_Molex:Molex_PicoBlade_53261-0471_1x04-1MP_P1.25mm_Horizontal",
         [("1", "3V3"), ("2", "SDA"), ("3", "SCL"), ("4", "GND"), ("MP", "GND")],
         note="Same pin order as the carrier's J4: a 1:1 cable. The carrier holds the I2C pull-ups.",
         mpn="Molex 53261-0471",
         verify="Pre-made PicoBlade cables come both 1:1 and reversed; order the 1:1 kind."),
    Part("U1", "Interface_Expansion:TCA9534", "TCA9534PWR", "Package_SO:TSSOP-16_4.4x5mm_P0.65mm",
         [("A0", "GND"), ("A1", "GND"), ("A2", "GND"),
          ("P0", "LED1"), ("P1", "LED2"), ("P2", "LED3"), ("P3", "LED4"), ("P4", "BTN"),
          ("GND", "GND"), ("SCL", "SCL"), ("SDA", "SDA"), ("VDD", "3V3")],
         note="8-bit I2C expander at address 0x20 (A2-A0 low); the carrier's INA228 is at 0x40. "
              "Each pin may sink 25 mA at Tj <= 65 C, 200 mA total (TI SCPS197). P5-P7 spare, "
              "INT unused: the firmware polls the button, since the box never deep-sleeps "
              "while it is listening for LoRa anyway.",
         mpn="TI TCA9534PWR", verify="LCSC stock number for factory assembly."),
    Part("C1", "Device:C", "100n", C0603, [("1", "3V3"), ("2", "GND")], "U1 decoupling."),
    Part("SW1", "Switch:SW_Push", "Booth button",
         "Button_Switch_SMD:SW_Push_1TS009xxxx-xxxx-xxxx_6x6x5mm",
         [("1", "BTN"), ("2", "GND")],
         note="6 x 6 mm tactile switch, 5 mm tall: its plunger reaches into the lid's bore, "
              "and the TPU boot over the bore presses it.",
         mpn="1TS009 6x6x5 mm", verify="Actuator height against the lid bore and boot travel."),
    R("R5", "10k", "BTN", "3V3", "Button pull-up: reads high until pressed."),
    Part("J2", "Connector_Generic_MountingPin:Conn_01x02_MountingPin", "External button",
         "Connector_JST:JST_SH_SM02B-SRSS-TB_1x02-1MP_P1.00mm_Horizontal",
         [("1", "BTN"), ("2", "GND"), ("MP", "GND")],
         note="In parallel with SW1, for a panel-mount button instead (the hard-case build: a "
              "stainless anti-vandal pushbutton in the lid). Its leads join a pre-crimped JST-SH "
              "pigtail in two lever splices, so nothing is soldered. Unused in the printed case.",
         mpn="JST SM02B-SRSS-TB", verify="LCSC stock number; pigtail length to the lid button."),
]

for i, (ref, label, colour, meaning) in enumerate(LIGHTS, 1):
    PARTS.append(Part(ref, "Device:LED", colour, LED0603, [("1", f"LED{i}"), ("2", f"LEDA{i}")],
                      note=f"{label}: {meaning}", verify="LCSC stock number and brightness in daylight."))
    # (3.3 V - 2.0 V) / 150 ohm = 8.7 mA, well inside the expander's limit; the
    # firmware blinks the ones that can last for days, to keep the average down.
    PARTS.append(R(f"R{i}", "150", "3V3", f"LEDA{i}", f"{label} light current: about 8.7 mA when on."))

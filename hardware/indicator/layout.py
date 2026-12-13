# layout.py - where the indicator board's parts go, for tools/gen_pcb.py.
# Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
"""Outline, placement and locating holes for the indicator board.

The board mounts parts-side up against the lid's underside: the LEDs face
their windows, and the switch's plunger reaches into the button bore. The
LED pitch (13 mm) and the switch and hole positions here are what the case's
lid is drawn around, so enclosure/case.scad reads the same numbers.
"""

W, H = 70.0, 20.0
CORNER = 1.5

# 13 mm apart, so each light's name ("Activity" is the longest) fits under it
# on the case, as in the user's sketch, with the button to their right.
LED_X = [11.0, 24.0, 37.0, 50.0]
LED_Y = 4.0
SW = (63.0, 9.5)

PLACE = {
    "J1": (3.6, 10.0, 270),        # cable enters from the left edge
    "D1": (LED_X[0], LED_Y, 0), "D2": (LED_X[1], LED_Y, 0),
    "D3": (LED_X[2], LED_Y, 0), "D4": (LED_X[3], LED_Y, 0),
    # each LED's resistor stands beside it, leaving the strip under the lights for their names
    "R1": (LED_X[0] + 3.0, LED_Y, 90), "R2": (LED_X[1] + 3.0, LED_Y, 90),
    "R3": (LED_X[2] + 3.0, LED_Y, 90), "R4": (LED_X[3] + 3.0, LED_Y, 90),
    "U1": (26.0, 14.5, 0),
    "C1": (32.5, 14.5, 90),
    "R5": (35.5, 14.5, 90),
    "SW1": (SW[0], SW[1], 0),
    "J2": (50.0, 16.5, 0),         # external button; opens onto the bottom edge
}

# Locating holes for the case's pegs: different sizes, so the board fits one way only.
HOLES = [(66.5, 17.5, 2.2), (12.0, 17.0, 2.7)]

POWER_NETS = {"GND"}

# Each light's name under it, in silkscreen: the hard case's lid is clear, so these
# are what people read there. The printed case's lid carries its own names.
SILK = [(name, x, LED_Y + 4.2, 1.5) for name, x in zip(("Power", "Activity", "Battery", "Fault"), LED_X)]

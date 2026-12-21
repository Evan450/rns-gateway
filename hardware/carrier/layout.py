# layout.py - where the carrier board's parts go, for tools/gen_pcb.py.
# Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
"""Board outline, part placement, locating holes and routing hints for the carrier."""

W, H = 106.0, 47.0              # board size, mm (rev A was 90 wide: rev B adds the microSD strip on the right)
CORNER = 2.0                    # outline corner radius

# ref: (x, y, rotation in degrees counter-clockwise), board-local mm, origin top-left.
# The cell holder fills the bottom; the circuit lives in the strip above it.
# Signal flow runs left to right: panel in, charger, cell, out to the Heltec.
PLACE = {
    "BT1": (45.0, 35.5, 180),     # + end on the right, next to the output side
    # panel input, wire enters from the left edge
    "J1": (6.5, 10.25, 270),
    "D2": (20.0, 3.5, 0), "D1": (20.0, 8.5, 0),
    "C3": (27.0, 3.25, 90), "C4": (30.75, 3.25, 90),
    "R1": (20.0, 13.0, 0), "C1": (20.0, 16.0, 0),
    "R2": (25.5, 11.5, 0), "C2": (25.5, 13.5, 0),
    # charger: FETs above the chip, where its gate-drive pins face
    "Q2": (36.0, 3.0, 0), "Q3": (36.0, 7.75, 0),
    "L1": (43.0, 5.0, 0),
    "U1": (38.0, 15.0, 0),
    "D3": (31.0, 10.0, 0), "C7": (31.0, 12.25, 0),
    "C6": (43.0, 14.5, 90), "C5": (37.0, 20.0, 0),
    "R3": (28.5, 16.0, 0), "R4": (28.5, 18.0, 0),
    "Q1": (24.5, 19.0, 0), "R5": (24.0, 21.75, 0), "R6": (20.0, 19.0, 0),
    "R10": (31.0, 16.5, 90), "R11": (31.0, 20.5, 90), "TH1": (45.0, 23.5, 0),
    "R8": (41.5, 20.0, 0), "R9": (41.5, 22.0, 0),
    "R7": (48.0, 11.5, 90), "C8": (50.5, 11.5, 90), "C9": (48.0, 17.0, 90),
    "R12": (56.0, 11.0, 0), "R13": (56.0, 13.0, 0),
    # cell protection, next to the cell's - end on the left
    "Q4": (3.5, 19.0, 0), "U2": (8.5, 19.0, 0), "Q5": (13.75, 19.0, 0),
    "R14": (2.5, 22.75, 0), "R15": (5.75, 22.75, 0), "C10": (9.0, 22.75, 0), "R16": (12.25, 22.75, 0),
    # measurement and the cables to the Heltec, top right
    "R17": (62.0, 12.0, 0), "U3": (68.5, 13.0, 0), "C11": (68.5, 17.0, 0),
    "R18": (74.0, 11.0, 0), "R19": (74.0, 13.0, 0),
    "J2": (53.75, 3.5, 180), "J3": (79.5, 3.5, 180),
    "J4": (64.75, 3.5, 180),      # lights board; all three cables leave into the case's cable gap
    # power switch and its shutdown handshake, between the shunt and the cell holder
    "Q6": (57.5, 16.5, 0), "Q7": (61.5, 16.5, 0),
    "R22": (57.5, 19.75, 0), "R23": (61.5, 19.75, 0),
    "D4": (57.5, 22.6, 0), "R20": (61.5, 22.75, 0),
    "R21": (64.0, 21.0, 90),
    # rev B: the 8-bit expander where rev A's PCA9536 was, close to the charge-off run
    "U4": (69.5, 21.5, 0), "C12": (65.0, 17.0, 0),
    "SW2": (79.3, 18.5, 0),       # reached from above with the lid open
    # rev B: the microSD strip, right of the cell holder. The socket's slot faces
    # the connector edge, where the case leaves open space beside the Heltec tray.
    "J5": (98.0, 7.6, 180),
    "R24": (88.5, 7.0, 90), "R25": (88.5, 10.0, 90), "R26": (88.5, 13.0, 90),
    "C15": (101.0, 16.5, 0), "R33": (91.5, 15.5, 0),
    "U5": (95.0, 19.5, 0), "C13": (91.5, 19.5, 90), "C14": (99.5, 20.0, 90), "R27": (95.0, 23.0, 0),
    "R28": (91.0, 26.5, 90), "R29": (93.5, 26.5, 90), "R30": (96.0, 26.5, 90),
    "R31": (98.5, 26.5, 90), "R32": (101.0, 26.5, 90),
}

# Locating holes for the case's pegs: different sizes, so the board fits one way only.
HOLES = [(3.0, 3.0, 3.2), (87.0, 21.5, 2.5)]

# Fine-pitch escapes laid before anything else routes: (ref, pad) -> via offset
# from the pad centre, mm. The charger's status pins sit between MPPSET and TS
# on its left side and have to cross the whole board to J3, so they leave on
# the bottom layer straight away.
FANOUT = {("U1", "3"): (-1.5, 0.0), ("U1", "5"): (0.0, 1.5)}

POWER_NETS = {"PANEL+", "VIN", "PH", "SRP", "VBAT", "VBAT_H", "CELL_N", "BN", "Q5_D", "VSW", "GND"}

SILK = [("rns-gateway", 98.0, 34.0, 1.0), ("carrier rev C", 98.0, 36.0, 1.0)]

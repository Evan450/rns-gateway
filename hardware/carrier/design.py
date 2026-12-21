# design.py - the carrier board's circuit: every part, value and connection.
# Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
"""The single source of truth for the carrier board's circuit.

gen_schematic.py turns this into carrier.kicad_sch. Change the circuit here,
never in the generated file. Each value carries the reason it was chosen, with
the datasheet figure behind it, so the schematic can be reviewed from this file.

Nets are named; a pin is listed as (pin name or number, net). Pins left out are
marked no-connect in the schematic, so ERC sees every pin as deliberate.
"""
from __future__ import annotations

from dataclasses import dataclass, field

R0603 = "Resistor_SMD:R_0603_1608Metric"
R1206 = "Resistor_SMD:R_1206_3216Metric"
C0603 = "Capacitor_SMD:C_0603_1608Metric"
C1206 = "Capacitor_SMD:C_1206_3216Metric"
C1210 = "Capacitor_SMD:C_1210_3225Metric"
SMA = "Diode_SMD:D_SMA"
SOD323 = "Diode_SMD:D_SOD-323"
SOT23 = "Package_TO_SOT_SMD:SOT-23"
SOT23_6 = "Package_TO_SOT_SMD:SOT-23-6"


@dataclass
class Part:
    ref: str
    lib: str            # "Library:Symbol"
    value: str
    footprint: str
    pins: list[tuple[str, str]]
    note: str = ""
    mpn: str = ""
    verify: str = ""    # something to check against a datasheet before ordering
    extra: dict = field(default_factory=dict)


def R(ref, value, a, b, note="", fp=R0603, mpn="", verify=""):
    return Part(ref, "Device:R", value, fp, [("1", a), ("2", b)], note, mpn, verify)


def C(ref, value, a, b, note="", fp=C0603, mpn=""):
    return Part(ref, "Device:C", value, fp, [("1", a), ("2", b)], note, mpn)


PARTS: list[Part] = [
    # --- panel input ---------------------------------------------------------
    Part("J1", "Connector:Screw_Terminal_01x02", "Solar panel",
         "TerminalBlock_WAGO:TerminalBlock_WAGO_2601-1102_1x02_P3.50mm_Horizontal",
         [("1", "PANEL+"), ("2", "GND")],
         note="Push-in terminal: strip the panel leads and push them in, no tools or solder. "
              "Pin 1 is +, marked on the silkscreen. Reversed leads are blocked by D2.",
         mpn="WAGO 2601-1102"),
    Part("D1", "Device:D_TVS", "SMAJ24A", SMA, [("1", "VIN"), ("2", "GND")],
         note="Surge clamp, after D2 so a reversed panel can't push current through it "
              "forwards. 24 V standoff sits above a 12 V panel's cold "
              "open-circuit voltage (~25 V worst case leaks only microamps); the BQ24650's "
              "33 V absolute max is protected for everything but a full-energy pulse.",
         mpn="SMAJ24A", verify="Unidirectional part on a bidirectional symbol: check pin 1 = cathode on the footprint."),
    Part("D2", "Device:D_Schottky", "SS34", SMA, [("K", "VIN"), ("A", "PANEL+")],
         note="Reverse-polarity block for the panel (TI app note's D1 position). 40 V, 3 A.",
         mpn="SS34"),
    R("R1", "2", "VIN", "SNUB", "Input damping RC with C1 (BQ24650 datasheet Fig. 16), "
      "tames the spike when a panel is plugged in hot.", fp=R1206),
    C("C1", "2.2u 50V", "SNUB", "GND", "Damping RC with R1.", fp=C1206),
    R("R2", "10", "VIN", "VCC_CHG", "VCC pin filter with C2 (datasheet Fig. 16, 4.7-30 ohm)."),
    C("C2", "1u 50V", "VCC_CHG", "GND", "VCC decoupling, next to U1 pin 1."),
    C("C3", "10u 50V", "VIN", "GND", "Buck input capacitor at Q2's drain.", fp=C1210),
    C("C4", "10u 50V", "VIN", "GND", "Second input capacitor (datasheet suggests ~20 uF at "
      "3-4 A; 2x10 uF is generous at 1 A).", fp=C1210),

    # --- charger -------------------------------------------------------------
    Part("U1", "Battery_Management:BQ24650", "BQ24650",
         "Package_DFN_QFN:Texas_RVA_VQFN-16-1EP_3.5x3.5mm_P0.5mm_EP2.14x2.14mm_ThermalVias",
         [("VCC", "VCC_CHG"), ("MPPSET", "MPPSET"), ("STAT1", "STAT1"), ("TS", "TS"),
          ("STAT2", "STAT2"), ("VREF", "VREF"), ("TERM_EN", "VREF"), ("VFB", "VFB"),
          ("SRN", "VBAT"), ("SRP", "SRP"), ("11", "GND"), ("REGN", "REGN"), ("LODRV", "LODRV"),
          ("PH", "PH"), ("HIDRV", "HIDRV"), ("BTST", "BTST"), ("17", "GND")],
         note="Solar MPPT charger. TERM_EN tied to VREF enables termination (pin must not float).",
         mpn="BQ24650RVAR"),
    R("R3", "301k", "VIN", "MPPSET", "MPPT set point: Vmpp = 1.2 V x (1 + R3/R4) = 8.44 V, "
      "for a 9 V-class panel. For another panel change R3 only."),
    R("R4", "49.9k", "MPPSET", "GND", "MPPT divider bottom."),
    Part("Q1", "Transistor_FET:2N7002", "2N7002", SOT23,
         [("G", "CHG_OFF"), ("S", "GND"), ("D", "MPPSET")],
         note="Firmware charge disable: pulls MPPSET under 75 mV. It can only stop charging, "
              "never override the temperature window.", mpn="2N7002"),
    R("R5", "100k", "CHG_OFF", "GND", "Holds Q1 off, so charging is enabled whenever the "
      "Heltec is off, booting, or unplugged."),
    R("R6", "1k", "CHG_OFF_H", "CHG_OFF", "Series resistor from U4's P2 (rev A: a Heltec GPIO)."),
    C("C5", "1u", "VREF", "GND", "VREF decoupling."),
    C("C6", "1u", "REGN", "GND", "REGN decoupling."),
    Part("D3", "Device:D_Schottky", "BAT54WS", SOD323, [("K", "BTST"), ("A", "REGN")],
         note="Bootstrap diode REGN -> BTST.", mpn="BAT54WS"),
    C("C7", "100n", "BTST", "PH", "Bootstrap capacitor."),
    Part("Q2", "Transistor_FET:AO3400A", "Si2318CDS", SOT23,
         [("G", "HIDRV"), ("S", "PH"), ("D", "VIN")],
         note="High-side switch. 40 V part (datasheet asks for 30 V+ under 20 V input, "
              "40 V+ above). G/S/D pinout as AO3400A.", mpn="Si2318CDS-T1-GE3",
         verify="Confirm Si2318CDS SOT-23 pinout is G=1, S=2, D=3."),
    Part("Q3", "Transistor_FET:AO3400A", "Si2318CDS", SOT23,
         [("G", "LODRV"), ("S", "GND"), ("D", "PH")],
         note="Low-side switch, same part.", mpn="Si2318CDS-T1-GE3",
         verify="Confirm Si2318CDS SOT-23 pinout is G=1, S=2, D=3."),
    Part("L1", "Device:L", "15u", "Inductor_SMD:L_Bourns_SRN6045TA", [("1", "PH"), ("2", "SRP")],
         note="Datasheet Table 1: 15 uH at 1 A. Saturation current must exceed 1.2 A.",
         mpn="Bourns SRN6045TA-150M", verify="Saturation current > 1.2 A."),
    R("R7", "0.04", "SRP", "VBAT", "Charge current sense: 40 mV full scale / 40 mOhm = 1.0 A "
      "(datasheet Table 1). Precharge and termination are 1/10 of that.", fp=R1206),
    C("C8", "100n", "SRP", "VBAT", "Across the sense resistor, as the datasheet requires."),
    C("C9", "10u 25V", "VBAT", "GND", "Output capacitor. With L1: f0 = 1/(2 pi sqrt(15u x 10u)) "
      "= 13 kHz, inside the 12-17 kHz the internal compensation wants.", fp=C1206),
    R("R8", "95.3k 0.1%", "VBAT", "VFB", "Float voltage: 2.1 V x (1 + R8/R9) = 4.10 V. "
      "Deliberately under 4.2 V: longer cell life in a hot box."),
    R("R9", "100k 0.1%", "VFB", "GND", "Float divider bottom."),
    R("R10", "4.99k", "VREF", "TS", "Thermistor window (see TH1): charging stops below ~4 C and "
      "above ~43 C (computed with every part at tolerance: 1.5-6.9 C and 41.6-44.9 C)."),
    R("R11", "34.0k", "TS", "GND", "Thermistor window, with R10. An open thermistor puts TS at "
      "87% of VREF (reads as too cold), a shorted one at 0% (too hot): both stop charging."),
    Part("TH1", "Device:Thermistor_NTC", "10k B3380", R0603, [("1", "TS"), ("2", "GND")],
         note="Battery thermistor, placed under the cell with a thermal pad so it reads the "
              "cell, not the air.", mpn="Murata NCP18XH103F03RB"),
    R("R12", "10k", "STAT1", "3V3", "STAT1 pull-up (open drain), read through U4's P3."),
    R("R13", "10k", "STAT2", "3V3", "STAT2 pull-up."),

    # --- battery and its protection -----------------------------------------
    Part("BT1", "Device:Battery_Cell", "18650", "Battery:BatteryHolder_Keystone_1042_1x18650",
         [("+", "VBAT"), ("-", "CELL_N")],
         note="One 18650 in an on-board holder. Polarity moulded into the holder and printed "
              "on the board; a cell put in backwards is blocked by Q4.", mpn="Keystone 1042"),
    Part("Q4", "Transistor_FET:AO3400A", "AO3400A", SOT23,
         [("G", "Q4_G"), ("S", "BN"), ("D", "CELL_N")],
         note="Reverse-cell protection, the same circuit the Heltec uses on its own battery "
              "input: on when the cell is the right way round, body diode blocks otherwise.",
         mpn="AO3400A"),
    R("R14", "1k", "VBAT", "Q4_G", "Q4 gate from the cell's positive end."),
    Part("U2", "Battery_Management:DW01A", "DW01A", SOT23_6,
         [("OD", "OD"), ("CS", "DW_CS"), ("OC", "OC"), ("VCC", "DW_VDD"), ("GND", "BN")],
         note="Cell protection: over-discharge, overcharge, overcurrent, short. Lets any plain "
              "18650 be used safely.", mpn="DW01A"),
    R("R15", "100", "VBAT", "DW_VDD", "DW01A supply filter (standard application)."),
    C("C10", "100n", "DW_VDD", "BN", "DW01A supply filter."),
    R("R16", "1k", "DW_CS", "GND", "DW01A current-sense input from pack negative."),
    Part("Q5", "Transistor_FET:Q_Dual_NMOS_S1G1D2S2G2D1", "FS8205A", SOT23_6,
         [("1", "BN"), ("2", "OD"), ("3", "Q5_D"), ("4", "GND"), ("5", "OC"), ("6", "Q5_D")],
         note="Dual common-drain switch driven by U2: FET 1 discharge, FET 2 charge.",
         mpn="FS8205A", verify="Confirm FS8205A SOT-23-6 pinout matches S1 G1 D S2 G2 D."),

    # --- power switch with a safe shutdown -------------------------------------
    # SW2 on: the Heltec gets power at once, in hardware. SW2 off: nothing is cut
    # yet. The firmware reads PWR_SENSE through U4, finishes writing and closes
    # what it has open, then drops PWR_HOLD, and only then does Q6 turn off.
    # So the switch can never cut power in the middle of a flash write, the way
    # pulling the battery can. If the firmware hangs, the ESP32's own hardware
    # watchdog reboots it with HOLD still latched in U4; the rebooted firmware
    # sees the switch off and finishes the shutdown.
    #
    # Rev C: R20-R22 were 1M, 100k and 1M. With the box off, Q6's gate is held
    # only by R20 and R22 while D4 leaks backwards through R21 into the dead
    # 3.3 V supply, and Schottky leakage grows about 100x from 25 C to 100 C. At
    # the datasheets' maxima the gate had 1.0 V of drive at 25 C, and Q6 may
    # conduct from 0.5 V: a box switched off in the sun could turn itself back
    # on. Now R21 limits the leak and R20/R22 swamp what's left (0.34 V at 60 C).
    # tools/test_power_switch.py simulates all of this from the values below.
    Part("SW2", "Switch:SW_SPDT", "Power", "Button_Switch_SMD:SW_SPDT_CK_JS102011SAQN",
         [("1", "PWR_SWn"), ("2", "GND")],
         note="Interior power switch, reached with the lid open. Pin 2 is the common: on "
              "grounds PWR_SWn, off leaves it pulled up to the cell. The third pin is unused.",
         mpn="C&K JS102011SAQN", verify="LCSC stock number; which slide position is on, for the silkscreen."),
    R("R20", "47k", "PWR_SWn", "VBAT", "Holds PWR_SWn at the cell when SW2 is off, against D4's "
      "leakage. 90 uA when on, nothing when off."),
    Part("D4", "Diode:BAT54C", "BAT54C", SOT23,
         [("1", "Q6_G"), ("2", "PWR_SENSE"), ("3", "PWR_SWn")],
         note="Common cathode on PWR_SWn. Anode 1: SW2 on pulls Q6's gate down. Anode 2: U4 reads "
              "the switch without ever seeing the cell's voltage, and nothing back-powers U4 "
              "while the Heltec is off.", mpn="BAT54C"),
    R("R21", "470k", "PWR_SENSE", "3V3", "PWR_SENSE pull-up: reads 1 when SW2 is off. High "
      "enough to limit what D4 can leak into a dead 3.3 V supply, low enough for U4's 1 uA input."),
    Part("Q6", "Transistor_FET:AO3401A", "AO3401A", SOT23,
         [("G", "Q6_G"), ("S", "VBAT"), ("D", "VSW")],
         note="P-FET in the Heltec's supply: about 70 mohm at -2.5 V gate drive, so 35 mV at 0.5 A "
              "even from a nearly flat cell. Its body diode still lets the Heltec's own USB charger "
              "reach the cell, as before.", mpn="AO3401A"),
    R("R22", "47k", "Q6_G", "VBAT", "Holds Q6 off unless SW2 or Q7 pulls its gate down, against "
      "Q7's leakage (5 uA max at 55 C). 90 uA when on, nothing when off."),
    Part("Q7", "Transistor_FET:AO3400A", "AO3400A", SOT23,
         [("G", "PWR_HOLD"), ("S", "GND"), ("D", "Q6_G")],
         note="Lets the firmware keep power on after SW2 goes off, until it has shut down.",
         mpn="AO3400A"),
    R("R23", "100k", "PWR_HOLD", "GND", "U4 powers up with its pins as inputs: HOLD defaults to off."),
    # Rev B: an 8-bit expander instead of rev A's 4-bit PCA9536, so the charger's
    # three slow signals move onto I2C and their GNSS-port pins carry the microSD
    # card instead (see the microSD section below). Same four registers, so the
    # firmware's driver is unchanged; only the address and the bit map move.
    Part("U4", "Interface_Expansion:TCA9534", "TCA9534PWR", "Package_SO:TSSOP-16_4.4x5mm_P0.65mm",
         [("A0", "3V3"), ("A1", "GND"), ("A2", "GND"),
          ("P0", "PWR_SENSE"), ("P1", "PWR_HOLD"), ("P2", "CHG_OFF_H"), ("P3", "STAT1"),
          ("P4", "STAT2"), ("P5", "SD_EN"), ("P6", "SD_CDn"),
          ("GND", "GND"), ("SCL", "SCL"), ("SDA", "SDA"), ("VDD", "3V3")],
         note="8-bit I2C port at 0x21 (A0 high; indicator board's TCA9534 is 0x20, INA228 0x40). "
              "P0 in: 0 = switch on. P1 out: 1 = hold power. P2 out: 1 = charger off. P3, P4 in: "
              "charger STAT1, STAT2. P5 out: 1 = card powered. P6 in: card detect. P7 spare. "
              "Every pin powers up as an input, so HOLD, charge-off and card power all start off "
              "through their pull-downs. No reset pin: its output latch survives an ESP32 reset, "
              "which is what makes the watchdog path above work. INT unused: polled every 200 ms.",
         mpn="TI TCA9534PWR", verify="LCSC stock number."),
    C("C12", "100n", "3V3", "GND", "U4 decoupling."),

    # --- current measurement --------------------------------------------------
    R("R17", "0.1 1%", "VSW", "VBAT_H", "Shunt in the Heltec's supply only. 0.5 A peak drops "
      "50 mV; INA228's 163.84 mV range gives ~3 uA resolution.", fp=R1206),
    Part("U3", "Sensor_Energy:INA228", "INA228", "Package_SO:TSSOP-10_3x3mm_P0.5mm",
         [("A1", "GND"), ("A0", "GND"), ("SDA", "SDA"), ("SCL", "SCL"), ("VS", "3V3"),
          ("GND", "GND"), ("Vbus", "VBAT_H"), ("Vin-", "VBAT_H"), ("Vin+", "VSW")],
         note="Power monitor at I2C 0x40. Powered from the Heltec's always-on 3.3 V: 640 uA "
              "measuring, under 5 uA in the shutdown mode the firmware can put it in.", mpn="INA228AIDGSR"),
    C("C11", "100n", "3V3", "GND", "INA228 decoupling."),
    R("R18", "4.7k", "SDA", "3V3", "I2C pull-up."),
    R("R19", "4.7k", "SCL", "3V3", "I2C pull-up."),

    # --- to the Heltec ---------------------------------------------------------
    Part("J2", "Connector_Generic_MountingPin:Conn_01x02_MountingPin", "To Heltec battery",
         "Connector_Molex:Molex_PicoBlade_53261-0271_1x02-1MP_P1.25mm_Horizontal",
         [("1", "VBAT_H"), ("2", "GND"), ("MP", "GND")],
         note="1.25 mm 2-pin, same as the Heltec's battery socket (pin 1 +). A reversed cable "
              "is blocked by the Heltec's own reverse protection.", mpn="Molex 53261-0271",
         verify="Match pin 1 to the Heltec V4.3's battery socket and the supplied cable."),
    Part("J3", "Connector_Generic_MountingPin:Conn_01x08_MountingPin", "To Heltec GNSS port",
         "Connector_Molex:Molex_PicoBlade_53261-0871_1x08-1MP_P1.25mm_Horizontal",
         [("1", "SD_CLK_H"), ("2", "SD_CMD_H"), ("3", "SD_D0_H"), ("4", "SCL"), ("5", "SDA"),
          ("6", "3V3"), ("8", "GND"), ("MP", "GND")],
         note="Uses the Heltec's unused GNSS socket instead of soldered headers. Pins on the "
              "Heltec V4.2 and V4.3 schematics (both ESP32-S3R2): 1 RST_GPS=GPIO42, "
              "2 PPS=GPIO41, 3 WAKE_UP=GPIO40, 4 RX_GPS=GPIO38, 5 TX_GPS=GPIO39, 6 always-on "
              "3V3, 7 switched 3V3, 8 GND. Pins 1-3 carry the card in 1-bit SD mode (the "
              "ESP32-S3 routes its SD controller to any GPIO); clock on pin 1, the end with only "
              "one neighbour. Rev C takes its 3.3 V from pin 6, not 7: Heltec's R21 (10k) turns "
              "pin 7 off whenever the ESP32 resets, and U4 would forget it was holding the power "
              "on. NOT for the V4 R8 board: there GPIO42 also switches pin 7 and has 100 nF to "
              "ground, and GPIO40 also switches Vext, so the card can't work.",
         mpn="Molex 53261-0871",
         verify="On the Heltec in hand: marked V4.3 with the ESP32-S3R2, and 3.3 V on pin 6."),

    # --- microSD card (rev B) ------------------------------------------------------
    # Optional in use, always fitted: the socket is cheap, the card is the
    # operator's choice. What gets stored, and why, is in ../SD_CARD.md.
    R("R24", "33", "SD_CLK_H", "SD_CLK", "Series damping at the cable's card end. With the "
      "firmware's weakest GPIO drive it keeps the 1-bit bus clean at 10-20 MHz over the cable."),
    R("R25", "33", "SD_CMD_H", "SD_CMD", "Series damping, CMD."),
    R("R26", "33", "SD_D0_H", "SD_D0", "Series damping, DAT0."),
    Part("U5", "Regulator_Linear:TLV75733PDBV", "TLV75733PDBV", "Package_TO_SOT_SMD:SOT-23-5",
         [("IN", "VBAT_H"), ("GND", "GND"), ("EN", "SD_EN"), ("OUT", "VSD")],
         note="The card's own 3.3 V, switched by U4 P5. Fed after the shunt, so the INA228 "
              "counts the card too. 1 A, 25 uA quiescent, under 1 uA off; the P version "
              "discharges its output when off, so the card always gets a clean power-on reset. "
              "Below ~3.4 V of cell the output tracks the cell (~100 mV under at 200 mA), still "
              "inside the card's 2.7-3.6 V. Its own regulator keeps write bursts (100-200 mA) off "
              "the ESP32's rail.", mpn="TI TLV75733PDBVR", verify="LCSC stock number."),
    C("C13", "1u", "VBAT_H", "GND", "U5 input capacitor."),
    C("C14", "10u", "VSD", "GND", "U5 output and the card's bulk capacitor (TLV757P is stable "
      "with 0.47-200 uF).", fp=C1206),
    C("C15", "100n", "VSD", "GND", "Card decoupling, at the socket's VDD pin."),
    R("R27", "100k", "SD_EN", "GND", "Card power off unless U4 drives P5 high."),
    R("R28", "10k", "SD_CMD", "VSD", "CMD pull-up (SD spec), to the card's rail so nothing is "
      "back-powered while the card is off."),
    R("R29", "10k", "SD_D0", "VSD", "DAT0 pull-up."),
    R("R30", "10k", "SD_D1", "VSD", "DAT1 pull-up: unused in 1-bit mode, but must not float."),
    R("R31", "10k", "SD_D2", "VSD", "DAT2 pull-up, as DAT1."),
    R("R32", "10k", "SD_D3", "VSD", "DAT3 pull-up: held high so the card starts in SD mode, not SPI."),
    R("R33", "100k", "SD_CDn", "3V3", "Card-detect pull-up: reads 1 with no card."),
    Part("J5", "Connector:Micro_SD_Card_Det2", "microSD",
         "Connector_Card:microSD_HC_Molex_104031-0811",
         [("DAT2", "SD_D2"), ("DAT3/CD", "SD_D3"), ("CMD", "SD_CMD"), ("VDD", "VSD"),
          ("CLK", "SD_CLK"), ("VSS", "GND"), ("DAT0", "SD_D0"), ("DAT1", "SD_D1"),
          ("DET_B", "GND"), ("DET_A", "SD_CDn"), ("SHIELD", "GND")],
         note="Push-pull microSD socket with a detect switch, 1.42 mm tall. Its slot faces the "
              "board's connector edge, into the open space beside the Heltec tray, so a card goes "
              "in and out with the lid open and no tools.",
         mpn="Molex 104031-0811",
         verify="Which way the detect switch works (closed with a card, as assumed here, or "
                "open); LCSC stock number."),

    # --- to the indicator board on the lid ----------------------------------------
    Part("J4", "Connector_Generic_MountingPin:Conn_01x04_MountingPin", "To indicator board",
         "Connector_Molex:Molex_PicoBlade_53261-0471_1x04-1MP_P1.25mm_Horizontal",
         [("1", "3V3"), ("2", "SDA"), ("3", "SCL"), ("4", "GND"), ("MP", "GND")],
         note="I2C and 3.3 V out to the lights-and-button board on the lid, "
              "through a keyed 4-way cable long enough to open the lid. Same pin order "
              "as the indicator board's J1, so the cable is straight through.",
         mpn="Molex 53261-0471",
         verify="Pre-made PicoBlade cables come both 1:1 and reversed; order the 1:1 kind."),
]

# devices.py - register-level models of the carrier's and indicator board's chips.
# Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
"""The simulated board the firmware talks to when there is no real one.

Each chip is modelled from its datasheet at the register level, power-on
defaults included, so the firmware's real drivers run against it unchanged:

  0x21 TCA9534  carrier (rev B): P0 power switch, P1 PWR_HOLD, P2 charge-off,
                P3/P4 charger STAT1/STAT2, P5 card power, P6 card detect
  0x40 INA228   carrier: battery voltage and current through R17 (0.1 ohm)
  0x20 TCA9534  indicator board: four LEDs (pin low = lit) and the button (P4)
  0x7F (test)   exists only here: lets a test ask the firmware to misbehave

Board ties them together the way the hardware does: whether the Heltec has
power (switch on, or the hold, or USB), its 3.3 V that powers all three chips,
the charger's status pins, a battery and the microSD socket.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field


class I2CDevice:
    def xfer(self, w: bytes, rlen: int) -> bytes | None:
        """Write w, then read rlen bytes. None means no acknowledge."""
        raise NotImplementedError

    def reset(self) -> None:
        """Power-on reset."""


class IoExpander(I2CDevice):
    """PCA9536 (4 pins) / TCA9534 (8 pins): input, output, polarity, config.

    Reading repeats the selected register; neither chip auto-increments.
    Unused upper bits of the 4-pin part read as 1.
    """

    def __init__(self, width: int, inputs=None):
        self.mask = (1 << width) - 1
        self.inputs = inputs or (lambda: self.mask)   # external levels on the pins
        self.writes: list[tuple[int, int]] = []        # (register, value), oldest first
        self.reset()

    def reset(self) -> None:
        self.ptr = 0
        self.output = 0xFF
        self.polarity = 0x00
        self.config = 0xFF

    def driven(self, pin: int) -> int | None:
        """The level an output pin drives, or None if it is an input (high-Z)."""
        if self.config >> pin & 1:
            return None
        return self.output >> pin & 1

    def input_reg(self) -> int:
        ext = self.inputs()
        level = (self.output & ~self.config) | (ext & self.config)   # outputs read back
        v = (level ^ self.polarity) & self.mask
        return v | (0xFF & ~self.mask)

    def xfer(self, w: bytes, rlen: int) -> bytes | None:
        if w:
            self.ptr = w[0] & 3
            for b in w[1:2]:
                self.writes.append((self.ptr, b))
                if self.ptr == 1:
                    self.output = b | (0xFF & ~self.mask)
                elif self.ptr == 2:
                    self.polarity = b & self.mask
                elif self.ptr == 3:
                    self.config = b | (0xFF & ~self.mask)
        regs = [self.input_reg(), self.output, self.polarity, self.config]
        return bytes([regs[self.ptr]] * rlen)


class INA228(I2CDevice):
    """INA228, from TI SLYS021A. The current, power and charge results depend
    on the SHUNT_CAL the firmware wrote, exactly as on the chip, so a wrong
    calibration shows up as wrong numbers rather than being papered over.

    It converts at the pace ADC_CONFIG asks for. Until the first set of readings
    after a start is done, VSHUNT, VBUS, CURRENT, POWER and DIETEMP keep what
    they had, and CNVRF in DIAG_ALRT stays 0. It powers up converting, one set
    every 3 ms. MODE 0 stops it."""

    R_SHUNT = 0.1   # R17 on the carrier
    CT_US = (50, 84, 150, 280, 540, 1052, 2074, 4120)
    AVG = (1, 4, 16, 64, 128, 256, 512, 1024)

    def __init__(self, board: "Board"):
        self.board = board
        self.reset()

    def reset(self) -> None:
        self.ptr = 0
        self.regs16 = {0x00: 0x0000, 0x01: 0xFB68, 0x02: 0x1000, 0x03: 0, 0x0B: 0x0001,
                       0x0C: 0x7FFF, 0x0D: 0x8000, 0x0E: 0x7FFF, 0x0F: 0x0000, 0x10: 0x7FF0,
                       0x11: 0xFFFF, 0x3E: 0x5449, 0x3F: 0x2281}
        self.energy_j = 0.0
        self.charge_c = 0.0
        self.last_t = self.board.now()
        self.shown = (0.0, 0.0, 0.0)      # volts, amps, die temperature in the result registers
        self.started = self.last_t        # when ADC_CONFIG was last written
        self.sets_seen = 0                # sets of readings CNVRF has already reported

    @property
    def converting(self) -> bool:
        return self.regs16[0x01] >> 12 != 0

    def sets_done(self) -> int:
        """Whole sets of readings finished since ADC_CONFIG was written."""
        cfg = self.regs16[0x01]
        cts = [self.CT_US[cfg >> sh & 7] for bit, sh in ((0x1000, 9), (0x2000, 6), (0x4000, 3)) if cfg & bit]
        if not cts:
            return 0
        return int((self.board.now() - self.started) / (sum(cts) * self.AVG[cfg & 7] * 1e-6))

    def current_lsb(self) -> float:
        cal = self.regs16[0x02] & 0x7FFF
        if self.regs16[0x00] & 0x10:   # ADCRANGE = 1 multiplies SHUNT_CAL by 4
            cal /= 4
        return cal / (13107.2e6 * self.R_SHUNT) if cal else 0.0

    def accumulate(self) -> None:
        t = self.board.now()
        dt = t - self.last_t if self.converting else 0.0
        self.last_t = t
        if self.sets_done():
            self.shown = (self.board.vbat, self.board.current_a, self.board.die_c)
        self.energy_j += abs(self.board.vbat * self.board.current_a) * dt
        self.charge_c += self.board.current_a * dt

    @staticmethod
    def _bytes(v: int, n: int) -> bytes:
        return (v & ((1 << 8 * n) - 1)).to_bytes(n, "big")

    def read_reg(self, reg: int) -> bytes:
        self.accumulate()
        (vbat, current_a, die_c), lsb = self.shown, self.current_lsb()
        if reg == 0x04:
            per = 78.125e-9 if self.regs16[0x00] & 0x10 else 312.5e-9
            return self._bytes(round(current_a * self.R_SHUNT / per) << 4, 3)
        if reg == 0x05:
            return self._bytes(round(vbat / 195.3125e-6) << 4, 3)
        if reg == 0x06:
            return self._bytes(round(die_c / 7.8125e-3), 2)
        if reg == 0x07:
            return self._bytes((round(current_a / lsb) if lsb else 0) << 4, 3)
        if reg == 0x08:
            v = round(abs(current_a * vbat) / (3.2 * lsb)) if lsb else 0
            return self._bytes(min(v, 0xFFFFFF), 3)
        if reg == 0x0B:
            done = self.sets_done()
            ready, self.sets_seen = done > self.sets_seen, done
            return self._bytes(self.regs16[0x0B] | (0x0002 if ready else 0), 2)
        if reg == 0x09:
            return self._bytes(round(self.energy_j / (16 * 3.2 * lsb)) if lsb else 0, 5)
        if reg == 0x0A:
            return self._bytes(round(self.charge_c / lsb) if lsb else 0, 5)
        return self._bytes(self.regs16.get(reg, 0), 2)

    def xfer(self, w: bytes, rlen: int) -> bytes | None:
        if w:
            self.ptr = w[0]
            if len(w) >= 3 and self.ptr in self.regs16 and self.ptr not in (0x3E, 0x3F):
                v = w[1] << 8 | w[2]
                if self.ptr == 0x00:
                    if v & 0x8000:   # RST
                        self.reset()
                        return b""
                    if v & 0x4000:   # RSTACC
                        self.energy_j = self.charge_c = 0.0
                    v &= 0x3FFF
                if self.ptr == 0x01:
                    self.accumulate()          # what it had measured up to now
                    self.started, self.sets_seen = self.board.now(), 0
                self.regs16[self.ptr] = v
        data = self.read_reg(self.ptr) if rlen else b""
        return (data * ((rlen // max(len(data), 1)) + 1))[:rlen]


class TestController(I2CDevice):
    """Address 0x7F, simulator only. Register 0 holds flags the firmware's test
    hooks read (built with CONFIG_GW_TEST_HOOKS); real boards have nothing here."""

    # One-shot: cleared once the firmware has read them, so the reboot that
    # follows doesn't do it again.
    HANG_IN_SHUTDOWN = 0x01    # stop feeding the task watchdog
    CRASH_IN_SHUTDOWN = 0x02   # abort(): panic and reboot
    # Register 1 holds options instead, which stay set.
    MESHT_SOON = 0x01          # visit the Meshtastic channel 3 s in every 10 s
    RELAY = 0x02               # the relay profile: WiFi off after 10 s of quiet, 5 s after a press at least

    def __init__(self):
        self.flags = 0
        self.options = 0

    def xfer(self, w: bytes, rlen: int) -> bytes | None:
        if w[:1] == b"\x01":
            return bytes([self.options]) * rlen
        v = self.flags
        if rlen:
            self.flags = 0
        return bytes([v]) * rlen


@dataclass
class Board:
    """The carrier, the Heltec's power and the indicator board, as one circuit."""
    switch_on: bool = True      # SW2
    usb: bool = False           # USB powers the Heltec whatever the switch says
    # The Heltec's 3.3 V (GNSS port pin 6), which powers the carrier's chips: up
    # whenever the Heltec has power, an ESP32 reset included.
    rail_on: bool = False
    vbat: float = 3.85
    current_a: float = 0.085    # into the Heltec; negative would mean charging through it
    die_c: float = 24.0
    stat1_high: bool = True     # BQ24650 status pins (open drain, pulled up)
    stat2_high: bool = True
    button: bool = False        # booth button held down
    card_in: bool = False       # a microSD card is in the socket
    clock: object = None        # callable returning seconds; time.monotonic if None
    devices: dict = field(default_factory=dict)
    log: list = field(default_factory=list)

    def __post_init__(self):
        self.io = IoExpander(8, inputs=self._io_pins)
        self.ina = INA228(self)
        self.lights = IoExpander(8, inputs=lambda: 0xFF & ~(0x10 if self.button else 0))
        self.test = TestController()
        self.devices = {0x21: self.io, 0x40: self.ina, 0x20: self.lights, 0x7F: self.test}
        # The Heltec's own SX1262: on the ESP32's 3.3 V, not the switched rail.
        # Other radios join through board.air (radio.RNodePeer).
        from radio import Air, SX1262
        self.air = Air(self.now)
        self.radio = SX1262(self.air, self.now)

    def _io_pins(self) -> int:
        """Levels on the carrier expander's pins when it doesn't drive them."""
        return ((0 if self.switch_on else 1)          # P0: R21 up, SW2 pulls it down
                | 0 << 1 | 0 << 2                     # P1, P2: R23 and R5 pull down
                | int(self.stat1_high) << 3 | int(self.stat2_high) << 4
                | 0 << 5                              # P5: R27 pulls down
                | (0 if self.card_in else 1) << 6     # P6: R33 up, the detect switch pulls down
                | 1 << 7)                             # P7: spare, floating; reads 1

    @property
    def chg_off(self) -> bool:
        """The charger is switched off (P2 driven high)."""
        return self.rail_on and self.io.driven(2) == 1

    @property
    def card_power(self) -> bool:
        return self.rail_on and self.io.driven(5) == 1

    def now(self) -> float:
        return self.clock() if self.clock else time.monotonic()

    @property
    def hold(self) -> bool:
        return self.rail_on and self.io.driven(1) == 1

    @property
    def powered(self) -> bool:
        return self.switch_on or self.hold or self.usb

    def lit(self) -> list[bool]:
        """Power, Activity, Battery, Fault: which LEDs are on."""
        if not self.rail_on:
            return [False] * 4
        return [self.lights.driven(i) == 0 for i in range(4)]

    def power_loss(self) -> None:
        """The Heltec lost power, and with it its 3.3 V and every chip on it."""
        self.rail_on = False
        for d in self.devices.values():
            d.reset()
        self.radio.power_off()
        self.radio.fe_mode = 0

    def power_up(self) -> None:
        self.rail_on = True

    def esp_reset(self) -> None:
        """The ESP32 rebooted: its GPIOs went back to inputs until the firmware
        drives them. The 3.3 V stays up, so the carrier's chips notice nothing."""
        self.radio.fe_mode = 0   # the front end's control pins float: off

    def i2c(self, addr: int, w: bytes, rlen: int) -> bytes | None:
        dev = self.devices.get(addr)
        if dev is None or (not self.rail_on and addr != 0x7F):
            return None   # nobody there, or the chips have no power
        return dev.xfer(bytes(w), rlen)

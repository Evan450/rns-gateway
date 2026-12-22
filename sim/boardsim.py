# boardsim.py - run the firmware in QEMU with a simulated carrier and lights board.
# Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
"""Espressif's QEMU emulates the ESP32-S3 itself: CPU, flash, timers,
watchdogs, UARTs and an Ethernet MAC. It has no I2C controller, no SX1262 and
no WiFi. So the firmware's simulated-board backend (firmware/components/
gw_board/src/board_sim.c) sends each I2C and GPIO request as a text line on
UART1, and this module answers from the chip models in devices.py.

It also plays the power supply. The Heltec has power while the switch is on,
or the carrier's expander holds it on, or USB is plugged in. When none of those is true
QEMU is killed on the spot, mid-instruction, like pulling the battery, and
every chip on the board resets. Turning the switch on starts QEMU again on
the same flash file, so whatever the firmware saved (or failed to) survives.

Deep sleep stops QEMU too, but the board keeps its power and its state, and
the firmware boots again when its time is up: sleep_scale of a real second for
each second it asked for.

    python boardsim.py            # boot it and print the console; Ctrl+C to stop
"""
from __future__ import annotations

import glob
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

from devices import Board

HERE = Path(__file__).resolve().parent
FW_BUILD = HERE.parent / "firmware" / "build-qemu"


def find_qemu() -> str | None:
    exe = "qemu-system-xtensa" + (".exe" if os.name == "nt" else "")
    hits = sorted(glob.glob(str(Path.home() / ".espressif" / "tools" / "qemu-xtensa" / "*" /
                                "qemu" / "bin" / exe)))
    return os.environ.get("GW_QEMU") or (hits[-1] if hits else shutil.which(exe))


def free_port(kind=socket.SOCK_STREAM) -> int:
    """A port nobody has. TCP and UDP ports are separate: one can be free and the other not."""
    with socket.socket(socket.AF_INET, kind) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Sim:
    def __init__(self, workdir: Path, board: Board | None = None, echo: bool = False,
                 flash: Path = FW_BUILD / "flash.bin", efuse: Path = FW_BUILD / "qemu_efuse.bin",
                 sd_image: Path | None = None):
        self.qemu = find_qemu()
        if not self.qemu:
            raise FileNotFoundError("qemu-system-xtensa not found (idf_tools.py install qemu-xtensa)")
        self.workdir = workdir
        workdir.mkdir(parents=True, exist_ok=True)
        self.flash = workdir / "flash.bin"
        self.efuse = workdir / "efuse.bin"
        shutil.copyfile(flash, self.flash)   # a fresh copy: tests never share NVS
        shutil.copyfile(efuse, self.efuse)
        self.board = board or Board()
        self.echo = echo
        self.lock = threading.RLock()
        self.lines: list[tuple[float, str]] = []   # console output, every boot
        self.events: list[tuple[float, str]] = []  # power-on, power-off, reset, exit
        self.tunnel_log: list[str] = []
        self.http_port = free_port()
        self.dns_port = free_port(socket.SOCK_DGRAM)   # on 127.0.0.1, forwarded to the box's port 53
        self.broken = ""          # why QEMU quit, if it did so by itself: it won't be started again
        # A raw disk image for QEMU's SD card. The socket's detect switch is the
        # board's card_in; QEMU's card itself is there for the whole run.
        self.sd_image = sd_image
        self.proc: subprocess.Popen | None = None
        self.qemu_extra: list[str] = os.environ.get("GW_QEMU_EXTRA", "").split()
        self.auto_power = True    # follow the board's power, starting and killing QEMU
        self.sleep_scale = 1 / 300   # the 10 minutes between looks at a flat battery take 2 s
        self.wake_at: float | None = None   # when the sleeping ESP32 boots again; None if awake
        self._stop = False
        self._console = self._listen()
        self._tunnel = self._listen()
        self._qemu_log = open(workdir / "qemu.log", "ab")
        self._sup = threading.Thread(target=self._supervise, daemon=True)

    # --- plumbing ---------------------------------------------------------------

    @staticmethod
    def _listen() -> socket.socket:
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        s.listen(1)
        s.settimeout(0.2)
        return s

    def _event(self, what: str) -> None:
        self.events.append((time.monotonic(), what))
        if self.echo:
            print(f"--- sim: {what}", flush=True)

    def _accept(self, srv: socket.socket, handler, proc) -> None:
        while not self._stop and proc.poll() is None:
            try:
                conn, _ = srv.accept()
            except (socket.timeout, OSError):
                continue
            threading.Thread(target=handler, args=(conn, proc), daemon=True).start()
            return

    def _lines_of(self, conn: socket.socket, proc):
        buf = b""
        conn.settimeout(0.2)
        while not self._stop:
            try:
                chunk = conn.recv(4096)
            except socket.timeout:
                if proc.poll() is not None:
                    return
                continue
            except OSError:
                return
            if not chunk:
                return
            buf += chunk
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                yield line.decode("utf-8", "replace").rstrip("\r")

    def _console_reader(self, conn, proc) -> None:
        for line in self._lines_of(conn, proc):
            line = re.sub(r"\x1b\[[0-9;]*m", "", line)
            self.lines.append((time.monotonic(), line))
            if self.echo:
                print(line, flush=True)

    def _tunnel_server(self, conn, proc) -> None:
        for line in self._lines_of(conn, proc):
            seq, _, body = line.partition(" ")
            if not seq.isdigit():
                self.tunnel_log.append(f"{line} -> (garbled, ignored)")
                continue
            with self.lock:
                if proc is not self.proc:
                    return
                try:
                    reply = self._answer(body)
                except (ValueError, IndexError) as e:   # junk must never kill the tunnel
                    reply = f"E {type(e).__name__}"
                self.tunnel_log.append(f"{line} -> {reply}")
                reply = f"{seq} {reply}"
                if not self._check_power() or self.wake_at is not None:
                    return   # the request cut the power or put it to sleep: QEMU is gone, no reply
            try:
                conn.sendall(reply.encode() + b"\n")
            except OSError:
                return

    def _answer(self, line: str) -> str:
        b = self.board
        parts = line.split()
        if not parts:
            return "N"
        if parts[0] == "H":
            # A boot, from power-on or a reset: the GPIOs are inputs again until
            # the firmware drives them.
            b.esp_reset()
            self._event("esp boot")
            return "A gwsim 1"
        if parts[0] == "I" and len(parts) == 4:
            addr, w, n = int(parts[1], 16), parts[2], int(parts[3])
            data = b"" if w == "-" else bytes.fromhex(w)
            got = b.i2c(addr, data, n)
            if got is None:
                return "N"
            return "A " + (got.hex() if n else "-")
        if parts[0] == "S" and len(parts) == 2:
            r = b.radio.spi(bytes.fromhex(parts[1]))
            return "A " + r.hex()
        if parts[0] == "R" and len(parts) >= 2:
            if parts[1] == "RESET":
                b.radio.reset()
                return "A"
            if parts[1] == "IRQ":
                return "A " + ("1" if b.radio.dio1() else "0")
            if parts[1] == "MODE" and len(parts) == 3:
                b.radio.fe_mode = int(parts[2])
                b.log.append((b.now(), f"rf {('off', 'rx', 'tx')[b.radio.fe_mode]}"))
                return "A"
            return "N"
        if parts[0] == "Z" and len(parts) == 2:
            self._sleep(int(parts[1]))
            return "asleep"
        return "N"

    # --- power ------------------------------------------------------------------

    def _sleep(self, seconds: int) -> None:
        """The ESP32 went into deep sleep. Caller holds the lock."""
        self.proc.kill()
        self.proc.wait()
        self.proc = None
        self.board.esp_reset()   # its pins float; everything else stays as it was
        self.wake_at = time.monotonic() + seconds * self.sleep_scale
        self._event(f"esp sleep {seconds}")

    def _launch(self) -> None:
        # -no-reboot: QEMU's warm reset leaves peripherals and interrupt routing
        # as they were, and about one crash-reboot in five then hung in an
        # interrupt storm inside uart_driver_install (seen with GDB). A real
        # chip resets all of that, so every reset here is a fresh QEMU on the
        # same flash, with the board's state kept. The cost: the firmware sees
        # every reset as power-on, so tests check the "esp reset" event instead.
        cmd = [self.qemu, "-M", "esp32s3", "-m", "32M", "-no-reboot",
               "-drive", f"file={self.flash},if=mtd,format=raw",
               "-drive", f"file={self.efuse},if=none,format=raw,id=efuse",
               "-global", "driver=nvram.esp32s3.efuse,property=drive,value=efuse",
               "-nic", f"user,model=open_eth,hostfwd=tcp:127.0.0.1:{self.http_port}-:80"
                       f",hostfwd=udp:127.0.0.1:{self.dns_port}-:53",
               *(["-drive", f"file={self.sd_image},if=sd,format=raw"] if self.sd_image else []),
               "-display", "none", "-monitor", "none",
               "-serial", f"tcp:127.0.0.1:{self._console.getsockname()[1]}",
               "-serial", f"tcp:127.0.0.1:{self._tunnel.getsockname()[1]}",
               *self.qemu_extra]
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        self.board.power_up()
        self.proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=self._qemu_log,
                                     stderr=self._qemu_log, creationflags=flags)
        self._event("power on" if self.wake_at is None else "esp wake")
        self.wake_at = None
        for srv, h in ((self._console, self._console_reader), (self._tunnel, self._tunnel_server)):
            threading.Thread(target=self._accept, args=(srv, h, self.proc), daemon=True).start()

    def _kill(self, why: str) -> None:
        if self.proc and self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait()
        self.proc = None
        self.wake_at = None
        self.board.power_loss()
        self._event(why)

    def _check_power(self) -> bool:
        """Kill QEMU if nothing powers the Heltec any more. Caller holds the lock."""
        if (self.proc or self.wake_at is not None) and self.auto_power and not self.board.powered:
            self._kill("power off")
            return False
        return True

    def _supervise(self) -> None:
        while not self._stop:
            with self.lock:
                if self.proc and self.proc.poll() is not None:
                    code = self.proc.returncode
                    self._event("esp reset" if code == 0 else f"qemu exited {code}")
                    self.proc = None
                    if code:
                        said = (self.workdir / "qemu.log").read_text(errors="replace")
                        self.broken = f"qemu exited {code}: {said[-600:]}"
                self._check_power()
                asleep = self.wake_at is not None and time.monotonic() < self.wake_at
                if (not self.proc and not self.broken and self.auto_power
                        and self.board.powered and not asleep):
                    self._launch()
            time.sleep(0.02)

    # --- what tests use ----------------------------------------------------------

    def start(self) -> "Sim":
        self._sup.start()
        return self

    def stop(self) -> None:
        self._stop = True
        with self.lock:
            if self.proc and self.proc.poll() is None:
                self.proc.kill()
                self.proc.wait()
        self._sup.join(2)
        for s in (self._console, self._tunnel):
            s.close()
        self._qemu_log.close()

    def __enter__(self):
        return self.start()

    def __exit__(self, *exc):
        self.stop()

    def set(self, **kw) -> None:
        """Change the board (switch_on=False, usb=True, vbat=3.3, ...) atomically."""
        with self.lock:
            for k, v in kw.items():
                if not hasattr(self.board, k):
                    raise AttributeError(k)
                setattr(self.board, k, v)

    def mark(self) -> int:
        return len(self.lines)

    def wait_for(self, pattern: str, timeout: float = 20.0, since: int = 0) -> re.Match:
        rx = re.compile(pattern)
        deadline = time.monotonic() + timeout
        i = since
        while time.monotonic() < deadline:
            while i < len(self.lines):
                m = rx.search(self.lines[i][1])
                i += 1
                if m:
                    return m
            if self.broken:
                raise RuntimeError(self.broken)
            time.sleep(0.02)
        tail = "\n".join(l for _, l in self.lines[-40:])
        raise TimeoutError(f"no {pattern!r} within {timeout}s; console tail:\n{tail}")

    def wait_event(self, what: str, timeout: float = 20.0, since: int = 0) -> float:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            for t, e in self.events[since:]:
                if e == what:
                    return t
            if self.broken:
                raise RuntimeError(self.broken)
            time.sleep(0.02)
        raise TimeoutError(f"no {what!r} event within {timeout}s; events: {self.events}")

    @property
    def running(self) -> bool:
        return self.proc is not None and self.proc.poll() is None


if __name__ == "__main__":
    import tempfile
    with Sim(Path(tempfile.mkdtemp(prefix="gwsim-")), echo=True) as sim:
        print(f"--- sim: status page at http://127.0.0.1:{sim.http_port}/status", flush=True)
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            pass
    sys.exit(0)

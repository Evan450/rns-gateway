# spice.py - run a circuit through the ngspice that ships inside KiCad.
# Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
"""A thin ctypes wrapper round KiCad's ngspice.dll, for checking a board's
analogue behaviour from the values in its design.py.

    from spice import Spice, value, resistor
    v = Spice().op(["V1 a 0 4.2", "R1 a b 1k", "R2 b 0 1k"], temp=25)
    v["b"]      # 2.1

The library is one per process and keeps no circuit between calls, so every
analysis takes the whole netlist. KiCad isn't needed for anything else here:
find_ngspice() returns None without it, and the tests skip.
"""
from __future__ import annotations

import ctypes
import os
import re
from pathlib import Path

SUFFIX = {"p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3, "": 1.0, "k": 1e3, "M": 1e6}


def find_ngspice() -> Path | None:
    root = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "KiCad"
    hits = sorted(root.glob("*/bin/ngspice.dll"))
    return hits[-1] if hits else None


def value(text: str) -> float:
    """'95.3k 0.1%' -> 95300.0, '10u 25V' -> 1e-05, '0.04' -> 0.04."""
    m = re.match(r"\s*([\d.]+)\s*([pnumkM]?)", text)
    if not m:
        raise ValueError(f"no value in {text!r}")
    return float(m.group(1)) * SUFFIX[m.group(2)]


class _Complex(ctypes.Structure):
    _fields_ = [("re", ctypes.c_double), ("im", ctypes.c_double)]


class _Vector(ctypes.Structure):
    _fields_ = [("name", ctypes.c_char_p), ("type", ctypes.c_int), ("flags", ctypes.c_short),
                ("real", ctypes.POINTER(ctypes.c_double)), ("comp", ctypes.POINTER(_Complex)),
                ("length", ctypes.c_int)]


_TEXT = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_void_p)
_EXIT = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_int, ctypes.c_bool, ctypes.c_bool,
                         ctypes.c_int, ctypes.c_void_p)
_BUSY = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_bool, ctypes.c_int, ctypes.c_void_p)


class Spice:
    _lib = None          # ngspice allows one instance per process
    _keep: tuple = ()    # callbacks must outlive the library
    log: list[str] = []

    def __init__(self) -> None:
        if Spice._lib is None:
            dll = find_ngspice()
            if dll is None:
                raise FileNotFoundError("ngspice.dll not found: KiCad isn't installed")
            os.add_dll_directory(str(dll.parent))
            lib = ctypes.CDLL(str(dll))
            say = _TEXT(lambda s, i, u: Spice.log.append(s.decode("utf-8", "replace")) or 0)
            stat = _TEXT(lambda s, i, u: 0)
            leave = _EXIT(lambda code, a, b, i, u: Spice.log.append(f"ngspice exit {code}") or 0)
            busy = _BUSY(lambda b, i, u: 0)
            lib.ngSpice_Init(say, stat, leave, None, None, busy, None)
            lib.ngGet_Vec_Info.restype = ctypes.POINTER(_Vector)
            lib.ngSpice_CurPlot.restype = ctypes.c_char_p
            lib.ngSpice_AllVecs.restype = ctypes.POINTER(ctypes.c_char_p)
            Spice._lib, Spice._keep = lib, (say, stat, leave, busy)

    def _run(self, lines: list[str], analysis: str, temp: float) -> dict[str, list[float]]:
        deck = ["* rns-gateway", *lines, f".options temp={temp}", analysis, ".end"]
        Spice.log.clear()
        arr = (ctypes.c_char_p * (len(deck) + 1))(*[s.encode() for s in deck], None)
        if self._lib.ngSpice_Circ(arr) or self._lib.ngSpice_Command(b"run"):
            raise RuntimeError("ngspice refused the circuit:\n" + "\n".join(Spice.log[-20:]))
        plot = self._lib.ngSpice_CurPlot()
        names, out = self._lib.ngSpice_AllVecs(plot), {}
        i = 0
        while names[i]:
            v = self._lib.ngGet_Vec_Info(plot + b"." + names[i])
            if v and v.contents.real:
                out[names[i].decode().lower()] = v.contents.real[:v.contents.length]
            i += 1
        self._lib.ngSpice_Command(b"destroy all")
        self._lib.ngSpice_Command(b"remcirc")
        if any("singular" in s or "failed" in s.lower() for s in Spice.log) or not out:
            raise RuntimeError("ngspice did not converge:\n" + "\n".join(Spice.log[-20:]))
        return out

    def op(self, lines: list[str], temp: float = 25) -> dict[str, float]:
        """DC operating point: node name -> volts, 'v1#branch' -> amps."""
        return {k: v[0] for k, v in self._run(lines, ".op", temp).items()}

    def tran(self, lines: list[str], step: float, stop: float, temp: float = 25):
        """Transient: node name -> samples, with 'time'."""
        return self._run(lines, f".tran {step} {stop} uic", temp)

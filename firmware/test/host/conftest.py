# conftest.py - builds gw_core into a shared library and wires it to the simulated board.
# Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
import ctypes
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
FW = HERE.parents[1]                       # firmware/
sys.path.insert(0, str(FW.parent / "sim"))  # rns-gateway/sim
from devices import Board  # noqa: E402

sys.path.insert(0, str(HERE))
import corelib  # noqa: E402


@pytest.fixture(scope="session")
def core_lib(tmp_path_factory):
    if not corelib.find_cc():
        pytest.skip("no C compiler for the host tests (set CC)")
    return corelib.build(tmp_path_factory.mktemp("core"))


XFER = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_uint8, ctypes.POINTER(ctypes.c_uint8), ctypes.c_size_t,
                        ctypes.POINTER(ctypes.c_uint8), ctypes.c_size_t)
PREPARE = ctypes.CFUNCTYPE(ctypes.c_bool, ctypes.c_uint32)


class Rig:
    """gw_core on one side of the bus, the simulated board on the other."""

    def __init__(self, lib):
        self.lib = lib
        self.t = 0.0
        self.board = Board(clock=lambda: self.t, rail_on=True)
        self.bus_log: list[tuple[int, bytes, int]] = []

        def xfer(addr, w, wlen, r, rlen):
            data = bytes(w[:wlen]) if wlen else b""
            self.bus_log.append((addr, data, rlen))
            got = self.board.i2c(addr, data, rlen)
            if got is None:
                return -1   # GW_ERR_NACK
            for i in range(rlen):
                r[i] = got[i]
            return 0

        self._xfer = XFER(xfer)   # keep a reference, or the callback is collected
        lib.host_set_bus(self._xfer)
        self._prepare = None

    def power_init(self, prepare, timeout_ms=10_000):
        self._prepare = PREPARE(prepare)
        self.lib.host_power_init(ctypes.cast(self._prepare, ctypes.c_void_p), timeout_ms)

    def ms(self) -> int:
        return int(self.t * 1000)


@pytest.fixture
def rig(core_lib):
    return Rig(core_lib)

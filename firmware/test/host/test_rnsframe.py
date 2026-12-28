# test_rnsframe.py - the length check every interface makes before a frame reaches microReticulum.
# Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
#
# A frame too short for its Reticulum header used to stall microReticulum's
# housekeeping (issue 123; gw_rnsframe.h). These pin down exactly which
# lengths get through, against the header sizes Python RNS uses.
import ctypes

import pytest

HEADER_1, HEADER_2 = 0x00, 0x40
MIN, MAX = 19, 35   # RNS.Reticulum.HEADER_MINSIZE, HEADER_MAXSIZE


@pytest.fixture
def ok(core_lib):
    f = core_lib.gw_rns_frame_ok
    f.argtypes = [ctypes.c_char_p, ctypes.c_size_t]
    f.restype = ctypes.c_bool

    def check(frame: bytes) -> bool:
        return f(frame, len(frame))
    return check


def frame(flags: int, n: int) -> bytes:
    return bytes([flags]) + bytes(n - 1) if n else b""


@pytest.mark.parametrize("n", range(0, MIN))
def test_shorter_than_any_header_is_refused(ok, n):
    assert not ok(frame(HEADER_1, n))
    assert not ok(frame(HEADER_2, n))


def test_header_1_needs_19_bytes(ok):
    assert ok(frame(HEADER_1, MIN))
    assert ok(frame(HEADER_1, 500))


@pytest.mark.parametrize("n", range(MIN, MAX))
def test_header_2_needs_35_bytes(ok, n):
    assert not ok(frame(HEADER_2, n))
    assert ok(frame(HEADER_2, MAX))


def test_other_flag_bits_do_not_change_the_floor(ok):
    # context flag, transport type, destination and packet types: all set
    assert ok(frame(0x3F, MIN))
    assert not ok(frame(0x3F, MIN - 1))
    assert not ok(frame(0x7F, MAX - 1))


def test_null_is_refused(core_lib):
    f = core_lib.gw_rns_frame_ok
    f.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
    f.restype = ctypes.c_bool
    assert not f(None, 40)

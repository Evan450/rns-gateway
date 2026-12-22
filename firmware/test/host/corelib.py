# corelib.py - compile gw_core into a shared library and load it with ctypes.
# Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
"""Used by the host tests (conftest.py) and by sim/optim_eval.py, so both run
the exact C code the firmware runs."""
from __future__ import annotations

import ctypes
import os
import shutil
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
CORE = HERE.parents[1] / "components" / "gw_core"
C, F, U32, I = ctypes.c_int, ctypes.c_float, ctypes.c_uint32, ctypes.c_int
# The radio bus's callbacks into Python (host_shim.c py_spi_t, py_ctl_t)
SPI_CB = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.POINTER(ctypes.c_uint8), ctypes.POINTER(ctypes.c_uint8), ctypes.c_size_t)
CTL_CB = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_int)


def find_cc() -> str | None:
    cc = os.environ.get("CC") or shutil.which("gcc")
    if cc:
        return cc
    fallback = r"C:\msys64\ucrt64\bin\gcc.exe"
    return fallback if Path(fallback).exists() else None


def build(out_dir: Path) -> ctypes.CDLL:
    cc = find_cc()
    if not cc:
        raise FileNotFoundError("no C compiler for gw_core (set CC)")
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / ("gwcore.dll" if os.name == "nt" else "libgwcore.so")
    srcs = [str(p) for p in sorted((CORE / "src").glob("*.c"))] + [str(HERE / "host_shim.c")]
    cmd = [cc, "-shared", "-O2", "-g", "-Wall", "-Wextra", "-Werror", "-std=c11",
           "-I", str(CORE / "include"), "-o", str(out), *srcs, "-lm"]
    cmd.insert(1, "-static-libgcc" if os.name == "nt" else "-fPIC")
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError("gw_core build failed:\n" + r.stderr)
    if os.name == "nt" and Path(cc).parent.exists():
        os.add_dll_directory(str(Path(cc).parent))
    lib = ctypes.CDLL(str(out))
    sig = {
        "host_ina_start": ([F, F], C), "host_ina_read": ([ctypes.POINTER(F)], C),
        "host_battery_light": ([I, I, F], C),
        "host_lowbatt_feed": ([I, F, F], C), "host_lowbatt_may_start": ([I, F, F, I], C),
        "host_power_start": ([U32], C), "host_power_poll": ([U32], C),
        "host_lights_lit": ([U32], C), "host_lights_update": ([U32], C),
        "host_lights_flash": ([I, U32, U32], None), "host_lights_next": ([U32, U32], U32),
        "host_power_init": ([ctypes.c_void_p, U32], None),
        "host_power_restores": ([], U32), "host_button_presses": ([], U32),
        "host_relay_init": ([F, F, F, F, U32, U32], None), "host_relay_feed": ([U32, I, I, I, I], C),
        "host_relay_timeout": ([], U32), "host_relay_gaps": ([I], U32),
        "host_opt_init": ([F, F, F, F], None),
        "host_opt_params": ([F, F, F, F, U32], None),
        "host_opt_context": ([I, I], I),
        "host_opt_choose": ([I, ctypes.POINTER(U32)], None),
        "host_opt_observe": ([I, U32, U32, I, U32], None),
        "host_opt_cost": ([U32, U32, I], F),
        "host_opt_weights": ([I, ctypes.POINTER(F)], None),
        "host_opt_gaps": ([I], U32), "host_opt_preset_arm": ([I], I), "host_opt_arm_ms": ([I], U32),
        "host_opt_state_size": ([], I),
        "host_opt_save": ([ctypes.c_char_p], None), "host_opt_load": ([ctypes.c_char_p], I),
        "host_dns_reply": ([ctypes.c_char_p, ctypes.c_size_t, U32, ctypes.c_char_p, ctypes.c_size_t],
                           ctypes.c_size_t),
        "host_power_set_outputs": ([I, I], C), "host_power_release_outputs": ([I], C),
        "host_power_read_inputs": ([], C),
        "host_lora_start": ([SPI_CB, CTL_CB, U32, U32, I, I, I, U32, U32], C),
        "host_lora_stop": ([], None),
        "host_lora_send": ([ctypes.c_char_p, ctypes.c_size_t], C),
        "host_lora_poll": ([U32, ctypes.c_char_p], ctypes.c_size_t),
        "host_lora_stats": ([ctypes.c_void_p], None),
        "host_lora_state": ([], C), "host_lora_slot_ms": ([], U32),
        "host_lora_bitrate": ([U32, I, I], U32), "host_lora_preamble": ([U32, I, I], C),
        "host_lora_airtime": ([U32, I, I, I, I], U32),
        "host_rnode_split": ([ctypes.c_char_p, ctypes.c_size_t, I, ctypes.c_char_p,
                              ctypes.POINTER(ctypes.c_size_t)], C),
        "host_rnode_reset": ([], None),
        "host_rnode_rx": ([ctypes.c_char_p, ctypes.c_size_t, ctypes.c_char_p], ctypes.c_size_t),
        "host_lora_peek": ([U32, U32, I, I, U32, U32, U32], None), "host_lora_peeking": ([], C),
        "host_mesht_reset": ([], None),
        "host_mesht_frame": ([ctypes.c_char_p, ctypes.c_size_t, I, I, U32], None),
        "host_mesht_stat": ([I], U32),
        "host_mesht_node": ([ctypes.c_uint, ctypes.POINTER(ctypes.c_int32)], C),
        "host_mesht_nodes": ([U32, U32, ctypes.POINTER(ctypes.c_uint)], ctypes.c_uint),
        "host_mesht_parse": ([ctypes.c_char_p, ctypes.c_size_t, ctypes.POINTER(U32)], C),
        "host_mesht_hops": ([ctypes.c_char_p, ctypes.c_size_t], C),
    }
    for name, (args, res) in sig.items():
        fn = getattr(lib, name)
        fn.argtypes = args
        fn.restype = res
    return lib


class Optimizer:
    """The firmware's WiFi timeout learner, driven from Python."""
    ARMS = 8

    def __init__(self, lib, on_w=0.28, wake_j=1.7, miss_j=50.0, low_x=3.0):
        self.lib = lib
        lib.host_opt_init(on_w, wake_j, miss_j, low_x)
        self.arms_ms = [lib.host_opt_arm_ms(a) for a in range(self.ARMS)]

    def params(self, eta=0.2, share=0.002, decay=0.99, margin=-0.02, min_gaps=10):   # = gw_opt_init's
        self.lib.host_opt_params(eta, share, decay, margin, min_gaps)

    def preset_arm(self, band):
        return self.lib.host_opt_preset_arm(band)

    def context(self, hour, low):
        return self.lib.host_opt_context(hour, int(low))

    def choose(self, ctx):
        out = (U32 * 4)()
        self.lib.host_opt_choose(ctx, out)
        return tuple(out)   # timeout_ms, arm, learner_arm, preset

    def observe(self, ctx, choice, gap_ms):
        self.lib.host_opt_observe(ctx, choice[1], choice[2], choice[3], int(min(gap_ms, 0xFFFFFFFE)))

    def cost(self, timeout_ms, gap_ms, low):
        return self.lib.host_opt_cost(timeout_ms, int(min(gap_ms, 0xFFFFFFFE)), int(low))

    def weights(self, ctx):
        out = (F * self.ARMS)()
        self.lib.host_opt_weights(ctx, out)
        return list(out)

    def save(self) -> bytes:
        buf = ctypes.create_string_buffer(self.lib.host_opt_state_size())
        self.lib.host_opt_save(buf)
        return buf.raw

    def load(self, blob: bytes) -> bool:
        return bool(self.lib.host_opt_load(blob))

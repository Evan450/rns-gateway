# test_rns.py - the Reticulum stack on the emulated ESP32-S3 computes what Python RNS computes.
# Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
"""Boots the firmware in QEMU and reads gw_rns_selftest's lines. The expected
values were produced by Python RNS (sim/rns_vectors.py), so a pass means the
microReticulum build for this chip, compiler and C library agrees with the
reference implementation byte for byte: identity and destination hashes,
Ed25519, X25519, and proof-of-work stamps."""
import os
import re
import shlex
import subprocess
from pathlib import Path

import pytest

DONE = r"rns: RNS selftest done failed=(\d+) \(vectors from Python RNS ([\d.]+)\)"
CHECKS = ("load_key", "public_key", "identity_hash", "destination_hash", "name_hash",
          "ed25519_sign", "ed25519_verify", "ed25519_rejects_forgery", "x25519_exchange",
          "stamp_python_valid", "stamp_python_value", "stamp_rejects_tampered",
          "stamp_mined", "random")


def test_reticulum_crypto_matches_python_rns_on_the_chip(make_sim):
    sim = make_sim()
    since = sim.mark()
    done = sim.wait_for(DONE, timeout=120, since=since)
    log = "\n".join(line for _, line in sim.lines[since:])
    results = dict(re.findall(r"RNS selftest (\w+) (ok|FAIL)", log))
    missing = [c for c in CHECKS if c not in results]
    failed = [c for c, r in results.items() if r != "ok"]
    assert not missing, f"checks never reported: {missing}"
    assert not failed, f"failed on the chip: {failed}\n" + "\n".join(
        l for l in log.splitlines() if "RNS selftest" in l)
    assert done.group(1) == "0"


def test_the_mined_stamp_is_reported_for_checking_by_python(make_sim):
    """The firmware prints the stamp it mined so Python RNS can confirm it
    independently: python sim/rns_vectors.py --check MATERIAL STAMP 10."""
    sim = make_sim()
    since = sim.mark()
    m = sim.wait_for(r"RNS selftest stamp_mined ok material=([0-9a-f]+) stamp=([0-9a-f]+) "
                     r"value=([\d.]+) rounds=(\d+) us=(\d+)", timeout=120, since=since)
    material, stamp, value = m.group(1), m.group(2), float(m.group(3))
    assert len(material) == (16 + 64 + 10) * 2     # destination hash + public key + name hash
    assert len(stamp) == 14 * 2
    assert value >= 10.0
    print(f"\nchip-mined stamp: {material} {stamp} (value {value})")
    # RNSGW_RNS_PYTHON: a command that runs a Python with RNS >= 1.6, e.g.
    # "wsl -e /home/me/mr/venv/bin/python" (README: Reticulum interop tests)
    cmd = os.environ.get("RNSGW_RNS_PYTHON")
    if not cmd:
        pytest.skip("set RNSGW_RNS_PYTHON to have Python RNS check the chip's stamp")
    script = Path(__file__).with_name("rns_vectors.py")
    if cmd.startswith("wsl"):
        drive, rest = str(script.resolve()).split(":", 1)
        script = f"/mnt/{drive.lower()}{rest.replace(chr(92), '/')}"
    r = subprocess.run(shlex.split(cmd) + [str(script), "--check", material, stamp, "10"],
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "valid=True" in r.stdout

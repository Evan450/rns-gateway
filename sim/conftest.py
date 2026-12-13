# conftest.py - QEMU fixtures for the emulator tests.
# Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))   # so `import devices` works when collected from elsewhere

from boardsim import FW_BUILD, Sim, find_qemu  # noqa: E402
from devices import Board  # noqa: E402


@pytest.fixture
def make_sim(tmp_path):
    if not find_qemu():
        pytest.skip("qemu-system-xtensa not installed")
    if not (FW_BUILD / "flash.bin").exists():
        pytest.skip("firmware not built: python firmware/build.py qemu")
    sims = []

    def make(sd_image=None, **board):
        sim = Sim(tmp_path / f"sim{len(sims)}", Board(**board), sd_image=sd_image)
        sims.append(sim)
        return sim.start()

    yield make
    for s in sims:
        s.stop()

# make_lora_fixture.py - real Reticulum announces for the LoRa emulator tests.
# Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
"""Run once with a Python that has RNS (in WSL here):

    wsl -e ~/mr/venv/bin/python sim/make_lora_fixture.py > sim/lora_announces.json

Writes two announces made by Python RNS, signed and stamped the way RNS
sends them: one small enough for a single LoRa frame, and one big enough
(over 254 bytes) that RNode framing splits it in two. They don't expire, and
a freshly booted box has seen none of them, so the tests can replay them."""
import json
import os
import sys
import tempfile

import RNS

cfg = tempfile.mkdtemp()
with open(os.path.join(cfg, "config"), "w") as f:   # no interfaces: nothing leaves this PC
    f.write("[reticulum]\n  enable_transport = No\n  share_instance = No\n[logging]\n  loglevel = 2\n[interfaces]\n")
RNS.Reticulum(configdir=cfg, loglevel=2)

out = {"rns_version": RNS.__version__, "announces": []}
for name, app_data in (("single", None), ("split", b"rns-gateway LoRa test " + bytes(range(150)))):
    identity = RNS.Identity()
    dest = RNS.Destination(identity, RNS.Destination.IN, RNS.Destination.SINGLE, "rnsgw", "loratest", name)
    pkt = dest.announce(app_data=app_data, send=False)
    if not pkt.packed:
        pkt.pack()
    out["announces"].append({"name": name, "dest": dest.hash.hex(), "raw": pkt.raw.hex(), "len": len(pkt.raw)})
json.dump(out, sys.stdout, indent=1)
print()

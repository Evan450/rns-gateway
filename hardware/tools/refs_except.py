# refs_except.py - every reference designator on a board but the ones named, comma-separated.
# Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
"""For kicad-cli's --component-filter, which can only include. The enclosure
checks use it to export the carrier without BT1 for the long-life build:

    py -3.13 refs_except.py ../carrier/carrier.kicad_pcb BT1
"""
import re
import sys


def refs_except(pcb_text: str, skip: set[str]) -> list[str]:
    refs = re.findall(r'\(property "Reference" "([^"]+)"', pcb_text)
    return sorted({r for r in refs if r not in skip and not r.startswith("#")})


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: refs_except.py BOARD.kicad_pcb [REF ...]")
    with open(sys.argv[1], encoding="utf-8") as f:
        out = refs_except(f.read(), set(sys.argv[2:]))
    if not out:
        sys.exit("no references found")
    print(",".join(out))

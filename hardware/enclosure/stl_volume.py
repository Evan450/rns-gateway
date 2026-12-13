# stl_volume.py - enclosed volume of an STL, in mm^3 (signed tetrahedra).
# Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
"""Used by build.sh: an interference check passes if the overlap has no volume.

Faces that merely touch (a board resting on its standoffs) come out of the
intersection as a flat sheet with zero volume; that is contact, not a clash.
"""
import re
import struct
import sys

import numpy as np


def triangles(path):
    b = open(path, "rb").read()
    if b[:5] == b"solid" and b"facet" in b[:400]:
        v = np.array(re.findall(rb"vertex\s+(\S+)\s+(\S+)\s+(\S+)", b), float)
    else:
        n = struct.unpack("<I", b[80:84])[0]
        rec = np.dtype([("n", "<3f4"), ("v", "<9f4"), ("a", "<u2")])
        v = np.frombuffer(b[84:84 + n * 50], dtype=rec)["v"].reshape(-1, 3).astype(float)
    return v.reshape(-1, 3, 3)


def volume(path):
    t = triangles(path)
    return abs(np.einsum("ij,ij->i", t[:, 0], np.cross(t[:, 1], t[:, 2])).sum()) / 6.0


if __name__ == "__main__":
    print(f"{volume(sys.argv[1]):.4f}")

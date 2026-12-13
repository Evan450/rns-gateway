# sdimage.py - card images for the emulator's SD slot.
# Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
import struct
from pathlib import Path


def make_fat16(path: Path, mb: int = 64, label: bytes = b"BOOTH TEST ") -> Path:
    """A blank FAT16 card image, no partition table ("super floppy"), the way
    mkfs.fat -F16 would lay it out: 512-byte sectors, 2 KB clusters, two FATs,
    512 root entries. Written here because nothing on this PC formats FAT."""
    sectors = mb * 2048
    spc, reserved, nfats, root_entries = 4, 1, 2, 512
    root_secs = root_entries * 32 // 512
    fat_secs = 1
    while True:   # smallest FAT that covers every cluster it leaves room for
        clusters = (sectors - reserved - root_secs - nfats * fat_secs) // spc
        if (clusters + 2) * 2 <= fat_secs * 512:
            break
        fat_secs += 1
    assert 4085 <= clusters < 65525, clusters   # inside FAT16's range
    bs = bytearray(512)
    bs[0:3] = bytes([0xEB, 0x3C, 0x90])   # jump over the BPB
    bs[3:11] = b"MSWIN4.1"
    struct.pack_into("<HBHBHHBHHHII", bs, 11, 512, spc, reserved, nfats, root_entries,
                     0, 0xF8, fat_secs, 32, 2, 0, sectors)   # total in the 32-bit field
    struct.pack_into("<BBBI11s8s", bs, 36, 0x80, 0, 0x29, 0x20261209, label, b"FAT16   ")
    bs[510:512] = bytes([0x55, 0xAA])     # boot sector signature
    with open(path, "wb") as f:
        f.truncate(sectors * 512)
        f.write(bs)
        for i in range(nfats):
            f.seek((reserved + i * fat_secs) * 512)
            f.write(bytes([0xF8, 0xFF, 0xFF, 0xFF]))   # entries 0 and 1: media byte, end of chain
    return path

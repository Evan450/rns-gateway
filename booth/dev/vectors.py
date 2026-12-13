# vectors.py - known answers from Python RNS + LXMF for the booth's browser code.
# Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
"""Writes ../test/vectors.json. Run it with a Python that has RNS 1.6 and LXMF,
e.g. in WSL: ~/rnsgw-interop/venv/bin/python booth/dev/vectors.py

Everything is derived from fixed seeds, so a rerun changes only the parts that
are random by design (IVs, ephemeral keys, announce random hashes). The JS
tests check those by decrypting or verifying, never by comparing bytes."""
import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

import RNS
import RNS.vendor.umsgpack as msgpack
from RNS import Stamps
from RNS.Cryptography import Token
import LXMF

OUT = Path(__file__).resolve().parent.parent / "test" / "vectors.json"


def h(b):
    return b.hex()


def main():
    cfg = tempfile.mkdtemp(prefix="booth-vec-")
    Path(cfg, "config").write_text("[reticulum]\n  enable_transport = No\n  share_instance = No\n[interfaces]\n")
    RNS.Reticulum(configdir=cfg, loglevel=RNS.LOG_CRITICAL)
    v = {"rns_version": RNS.__version__, "lxmf_version": LXMF.__version__}

    # stamp cost -> target table
    v["cost_fp"] = Stamps.COST_FP
    v["mantissa_bits"] = Stamps.MANTISSA_BITS
    v["tab"] = [str(x) for x in Stamps.TAB]
    v["targets"] = {str(c): format(Stamps.target_from_cost(c), "064x") for c in (0, 1, 8, 10, 12.5, 15.8, 23.5, 25, 99.9)}

    # identity from a fixed seed (unclamped on purpose: both sides must clamp)
    prv = hashlib.sha512(b"rnsgw booth vector identity").digest()
    me = RNS.Identity.from_bytes(prv)
    v["identity"] = {"prv": h(prv), "pub": h(me.get_public_key()), "hash": h(me.hash)}
    dest = RNS.Destination(me, RNS.Destination.IN, RNS.Destination.SINGLE, "lxmf", "delivery")
    v["identity"]["lxmf_dest"] = h(dest.hash)
    v["identity"]["lxmf_name_hash"] = h(dest.name_hash)
    msg = b"rnsgw booth vector message"
    v["sign"] = {"message": h(msg), "signature": h(me.sign(msg))}
    plain = RNS.Destination(None, RNS.Destination.OUT, RNS.Destination.PLAIN, "rnstransport", "path", "request")
    v["path_request_dest"] = h(plain.hash)

    # HKDF and Token
    ikm, salt = hashlib.sha256(b"ikm").digest(), hashlib.sha256(b"salt").digest()[:16]
    v["hkdf"] = {"ikm": h(ikm), "salt": h(salt), "okm": h(RNS.Cryptography.hkdf(64, ikm, salt, None)),
                 "okm_nosalt": h(RNS.Cryptography.hkdf(64, ikm, None, None))}
    key = hashlib.sha512(b"token key").digest()
    tok_plain = b"a token's plaintext, longer than one AES block"
    v["token"] = {"key": h(key), "plaintext": h(tok_plain), "token": h(Token(key).encrypt(tok_plain))}

    # Encrypted to our identity, as any sender would (ephemeral X25519 + HKDF + Token)
    secret = "Hello from Python RNS, éè \U0001F4E1".encode("utf-8")
    v["encrypted_to_me"] = {"plaintext": h(secret), "ciphertext": h(me.encrypt(secret))}

    # msgpack encodings the JS encoder must reproduce byte for byte
    samples = [None, True, False, 0, 1, 127, 128, 255, 256, 65535, 65536, 2**32, -1, -32, -33, -129, -40000,
               1765280000.125, 0.0, "", "booth", "é" * 40, b"", b"\x00\xff", b"x" * 300,
               [], [1, [2, b"3"]], {}, {1: b"a", 2: "b"}, [1765280000.5, b"", b"hello", {}]]
    v["msgpack"] = [{"value": repr(s), "packed": h(msgpack.packb(s))} for s in samples]

    # Path request stamp material and an announce stamp check
    v["stamp_check"] = []
    for cost in (8, 12.5):
        material = hashlib.sha256(b"material %r" % cost).digest()
        stamp, value = Stamps.generate_stamp(material, cost, expand_rounds=0, size=14)
        v["stamp_check"].append({"material": h(material), "cost": cost, "stamp": h(stamp),
                                 "value": value, "valid": Stamps.stamp_valid(stamp, cost, material)})

    # An announce from a Python LXMF peer, stamped at the default value
    peer_prv = hashlib.sha512(b"rnsgw booth vector peer").digest()
    peer = RNS.Identity.from_bytes(peer_prv)
    router = LXMF.LXMRouter(identity=peer, storagepath=tempfile.mkdtemp(prefix="booth-lxmf-"))
    pdest = router.register_delivery_identity(peer, display_name="Python Peer", stamp_cost=None)
    pdest._await_stamp()
    pkt = pdest._announce(app_data=router.get_announce_app_data(pdest.hash), send=False)
    pkt.pack()
    v["peer"] = {"prv": h(peer_prv), "pub": h(peer.get_public_key()), "lxmf_dest": h(pdest.hash),
                 "announce_raw": h(pkt.raw), "display_name": "Python Peer", "link_cost": pdest.get_link_cost(),
                 "ratchet": h(RNS.Identity._ratchet_public_bytes(pdest.ratchets[0])) if pdest.ratchets else None}

    # An LXMF message from the peer to us, packed the way it goes over a link
    me_out = RNS.Destination(me, RNS.Destination.OUT, RNS.Destination.SINGLE, "lxmf", "delivery")
    m = LXMF.LXMessage(me_out, pdest, "Reply from the mesh — café", "Title", desired_method=LXMF.LXMessage.DIRECT)
    m.pack()
    v["lxmf_in"] = {"packed": h(m.packed), "content": "Reply from the mesh — café", "title": "Title",
                    "timestamp": m.timestamp, "hash": h(m.hash)}

    OUT.parent.mkdir(exist_ok=True)
    tmp = OUT.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(v, indent=1))
    assert tmp.stat().st_size > 1000
    tmp.replace(OUT)
    print(f"wrote {OUT} (RNS {RNS.__version__}, LXMF {LXMF.__version__})")
    os._exit(0)   # RNS leaves threads running


if __name__ == "__main__":
    sys.exit(main())

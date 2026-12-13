# test_dns.py - the captive-portal DNS replies, on the PC.
# Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
import ctypes
import random
import socket
import struct

import pytest

BOX = socket.inet_aton("192.168.4.1")
BOX_IP = struct.unpack("<I", BOX)[0]   # the bytes in memory order, as the firmware holds them


@pytest.fixture
def reply(core_lib):
    def call(q: bytes, cap: int = 512) -> bytes:
        out = ctypes.create_string_buffer(cap)
        n = core_lib.host_dns_reply(q, len(q), BOX_IP, out, cap)
        assert n <= cap
        return out.raw[:n]
    return call


def name(n: str) -> bytes:
    return b"".join(bytes([len(p)]) + p.encode() for p in n.split(".")) + b"\0"


def query(qname="connectivitycheck.gstatic.com", qtype=1, qclass=1, ident=0x1234, flags=0x0100, qd=1):
    return struct.pack(">HHHHHH", ident, flags, qd, 0, 0, 0) + name(qname) + struct.pack(">HH", qtype, qclass)


def header(r: bytes):
    return struct.unpack(">HHHHHH", r[:12])


def test_a_query_gets_the_box(reply):
    q = query()
    r = reply(q)
    ident, flags, qd, an, ns, ar = header(r)
    assert ident == 0x1234
    assert flags & 0x8000 and flags & 0x0400          # a response, authoritative
    assert flags & 0x0100                             # RD copied back
    assert flags & 0x000F == 0                        # NOERROR
    assert (qd, an, ns, ar) == (1, 1, 0, 0)
    assert r[12:len(q)] == q[12:]                     # the question, echoed
    rr = r[len(q):]
    assert rr[:2] == b"\xc0\x0c"                      # name points at the question
    rtype, rclass, ttl, rdlen = struct.unpack(">HHIH", rr[2:12])
    assert (rtype, rclass, rdlen) == (1, 1, 4) and 0 < ttl <= 60
    assert rr[12:16] == BOX


@pytest.mark.parametrize("qname", ["captive.apple.com", "www.msftconnecttest.com", "a", "x" * 63 + ".b"])
def test_every_name_is_the_box(reply, qname):
    r = reply(query(qname))
    assert header(r)[3] == 1 and r[-4:] == BOX


def test_aaaa_gets_no_answer_so_phones_use_ipv4(reply):
    r = reply(query(qtype=28))
    assert header(r)[3] == 0 and header(r)[1] & 0x000F == 0


def test_responses_are_never_answered(reply):
    assert reply(query(flags=0x8100)) == b""          # a reflected reply must not start a loop


def test_other_opcodes_get_notimp(reply):
    r = reply(query(flags=0x1000))                    # opcode 2, STATUS
    assert header(r)[1] & 0x000F == 4 and len(r) == 12


@pytest.mark.parametrize("bad", [
    b"",
    b"\x12\x34\x01\x00\x00\x01",                                   # short header
    query()[:-1],                                                  # type/class cut off
    query()[:20],                                                  # name cut off
    struct.pack(">HHHHHH", 1, 0x100, 1, 0, 0, 0) + b"\xc0\x0c" + b"\0\1\0\1",   # pointer in a question
    struct.pack(">HHHHHH", 1, 0x100, 0, 0, 0, 0),                  # no question
    struct.pack(">HHHHHH", 1, 0x100, 1, 0, 0, 0) + (b"\x3f" + b"a" * 63) * 5 + b"\0\0\1\0\1",  # name > 255
    query() + b"\0" * 600,                                         # longer than UDP DNS allows
])
def test_malformed_packets_are_ignored(reply, bad):
    assert reply(bad) == b""


def test_a_small_output_buffer_is_refused(reply):
    assert reply(query(), cap=100) == b""


def test_extra_questions_are_dropped(reply):
    q = query(qd=2)
    r = reply(q + name("second.example") + struct.pack(">HH", 1, 1))
    assert header(r)[2] == 1 and header(r)[3] == 1 and r[-4:] == BOX


def test_random_packets_never_break_it(reply):
    # Anyone on the booth's WiFi can send anything to port 53.
    rng = random.Random(1)
    good = query()
    for i in range(20000):
        if i % 2:
            pkt = bytes(rng.randrange(256) for _ in range(rng.randrange(0, 80)))
        else:   # a real query with a few bytes flipped: reaches the deeper paths
            b = bytearray(good)
            for _ in range(rng.randrange(1, 4)):
                b[rng.randrange(len(b))] = rng.randrange(256)
            pkt = bytes(b[:rng.randrange(len(b) + 1)])
        r = reply(pkt)
        if r:
            assert r[:2] == pkt[:2] and r[2] & 0x80

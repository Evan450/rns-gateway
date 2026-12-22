# test_visitors.py - many booth visitors at once, and ones who vanish: the firmware in QEMU.
# Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
"""The box has one web server for the pages and every visitor's WebSocket, so
what one phone does can cost the others. These tests put visitors on the real
firmware from plain Python sockets and check that it doesn't.

The mesh side is a Python stand-in for rnsd on the box's TCP uplink. A visitor
announces an address (a real, stamped announce, from lora_announces.json), so
the box learns the way to them, and then any packet the uplink sends to that
address has to go out over that visitor's WebSocket.
"""
import json
import os
import socket
import struct
import threading
import time
import urllib.request
from pathlib import Path

import pytest

ANNOUNCE = json.loads((Path(__file__).parent / "lora_announces.json").read_text())["announces"][0]
UPLINK_PORT = 42420      # CONFIG_GW_UPLINK_PORT in firmware/sdkconfig.qemu


class Uplink:
    """Listens where the box dials out, and speaks Python RNS's TCPInterface framing."""

    def __init__(self):
        self.srv = socket.socket()
        self.srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            self.srv.bind(("127.0.0.1", UPLINK_PORT))
        except OSError as e:
            self.srv.close()
            pytest.skip(f"port {UPLINK_PORT} is taken on this PC ({e})")
        self.srv.listen(1)
        self.box = None
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self):
        while True:
            try:
                conn, _ = self.srv.accept()
            except OSError:
                return
            self.box = conn
            threading.Thread(target=self._drain, args=(conn,), daemon=True).start()

    @staticmethod
    def _drain(conn):
        try:
            while conn.recv(4096):
                pass
        except OSError:
            pass

    def send(self, packet: bytes):
        body = packet.replace(b"\x7d", b"\x7d\x5d").replace(b"\x7e", b"\x7d\x5e")
        self.box.sendall(b"\x7e" + body + b"\x7e")

    def close(self):
        self.srv.close()
        if self.box:
            self.box.close()


@pytest.fixture
def uplink():
    u = Uplink()
    yield u
    u.close()


class Visitor:
    """A booth visitor's WebSocket, from the handshake up."""

    def __init__(self, sim, rcvbuf=None):
        self.s = socket.socket()
        if rcvbuf:
            self.s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, rcvbuf)
        self.s.settimeout(10)
        self.s.connect(("127.0.0.1", sim.http_port))
        self.s.sendall(b"GET /ws HTTP/1.1\r\nHost: box\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                       b"Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\nSec-WebSocket-Version: 13\r\n\r\n")
        self.buf = b""
        while b"\r\n\r\n" not in self.buf:
            self.buf += self._more()
        head, self.buf = self.buf.split(b"\r\n\r\n", 1)
        assert b" 101 " in head.split(b"\r\n")[0], head

    def _more(self):
        got = self.s.recv(4096)
        if not got:
            raise ConnectionError("the box closed the WebSocket")
        return got

    def send(self, packet: bytes):
        mask = os.urandom(4)
        n = len(packet)
        head = bytes([0x82, 0x80 | n]) if n < 126 else bytes([0x82, 0xFE]) + struct.pack(">H", n)
        self.s.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(packet)))

    def recv(self, timeout: float) -> bytes:
        """The next packet; raises socket.timeout, or ConnectionError if the box hung up."""
        self.s.settimeout(timeout)
        while True:
            if len(self.buf) >= 2:
                assert self.buf[0] == 0x82, f"not a whole binary frame: {self.buf[:8].hex()}"
                n, at = self.buf[1], 2
                if n == 126 and len(self.buf) >= 4:
                    n, at = struct.unpack(">H", self.buf[2:4])[0], 4
                if (n != 126 or at == 4) and len(self.buf) >= at + n:
                    pkt, self.buf = self.buf[at:at + n], self.buf[at + n:]
                    return pkt
            self.buf += self._more()

    def close(self):
        self.s.close()


def up(sim, uplink=None) -> str:
    """Wait for the box to be ready; returns its transport identity."""
    ident = sim.wait_for(r"rns: RNS NODE identity=([0-9a-f]{32})", timeout=120).group(1)
    sim.wait_for(r"rns: RNS NODE up", timeout=120)
    sim.wait_for(r"gw: NET booth page", timeout=60)
    if uplink:
        sim.wait_for(r"rns: RNS UPLINK connected", timeout=60)
    return ident


def status(sim, timeout=10) -> tuple[dict, float]:
    t = time.monotonic()
    body = urllib.request.urlopen(f"http://127.0.0.1:{sim.http_port}/status", timeout=timeout).read()
    return json.loads(body), time.monotonic() - t


def announce(sim, visitor):
    """The visitor announces an address, so the box knows the way to them."""
    before = status(sim)[0]["rns"]["announces_heard"]
    visitor.send(bytes.fromhex(ANNOUNCE["raw"]))
    deadline = time.monotonic() + 20
    while status(sim)[0]["rns"]["announces_heard"] <= before:
        assert time.monotonic() < deadline, "the box never took the visitor's announce"
        time.sleep(0.2)


def packet_for(ident: str, n: int, size: int) -> bytes:
    """A data packet for the announced address, handed to the box to carry (HEADER_2,
    transport). The box can't read a packet's data, so any bytes will do."""
    return (bytes([0x50, 0x00]) + bytes.fromhex(ident) + bytes.fromhex(ANNOUNCE["dest"]) + b"\x00" +
            struct.pack(">I", n) + os.urandom(size))


def number(pkt: bytes) -> int | None:
    """The n of a packet_for() as the visitor gets it, transport header gone; None for anything else."""
    if len(pkt) < 23 or pkt[0] & 0x03 or pkt[2:18].hex() != ANNOUNCE["dest"]:
        return None
    return struct.unpack(">I", pkt[19:23])[0]


def test_a_quiet_visitor_keeps_their_place_while_others_load_pages(make_sim):
    """A full web server drops whoever has been idle longest. A visitor waiting
    for a reply is exactly that, and must not be the one to go."""
    sim = make_sim()
    up(sim)
    quiet = Visitor(sim)
    sim.wait_for(r"rns: RNS BOOTH open n=1")
    phones = []
    try:
        for _ in range(30):         # browsers keep their connections open, as these do
            s = socket.create_connection(("127.0.0.1", sim.http_port), timeout=10)
            s.sendall(b"GET /icon.svg HTTP/1.1\r\nHost: box\r\n\r\n")
            assert s.recv(4096).startswith(b"HTTP/1.1 200")
            phones.append(s)
        with pytest.raises(socket.timeout):
            quiet.recv(2)           # nothing to say to them, and still connected
        assert status(sim)[0]["rns"]["visitors"] == 1
    finally:
        for s in phones:
            s.close()


def test_a_full_house_turns_nobody_away(make_sim):
    """With every connection taken, the next phone gets the seat of whoever has
    been idle longest, and is served. ESP-IDF's server sometimes ordered the
    same seat cleared twice, and the second time it was the newcomer in it."""
    sim = make_sim()
    up(sim)
    turned_away, done = [], threading.Event()

    def lookups():   # what phones do all the while; it also makes the race likelier
        query = b"\x42\x42\x01\x00\x00\x01\0\0\0\0\0\0\x04mesh\x05booth\0\0\x01\0\x01"
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            while not done.is_set():
                s.sendto(query, ("127.0.0.1", sim.dns_port))
                time.sleep(0.001)

    def phones():
        held = []
        for _ in range(200):
            s = socket.create_connection(("127.0.0.1", sim.http_port), timeout=10)
            held.append(s)          # browsers keep their connections open
            try:
                s.sendall(b"GET /icon.svg HTTP/1.1\r\nHost: box\r\n\r\n")
                if not s.recv(4096).startswith(b"HTTP/1.1 200"):
                    turned_away.append("closed")
            except OSError as e:
                turned_away.append(repr(e))
            if len(held) > 12:
                held.pop(0).close()
        for s in held:
            s.close()

    threading.Thread(target=lookups, daemon=True).start()
    crowd = [threading.Thread(target=phones) for _ in range(3)]
    for t in crowd:
        t.start()
    for t in crowd:
        t.join()
    done.set()
    assert not turned_away, f"{len(turned_away)} of 600 phones got no page"


@pytest.mark.parametrize("busy", [False, True], ids=["idle", "busy"])
def test_a_burst_reaches_a_visitor_whole(make_sim, uplink, busy):
    """A visitor who has just walked up is sent everyone the box has heard, up to
    64 announces at once. None may be lost on the way to the web server, even
    while it is stuck sending a page to a phone at the edge of WiFi range."""
    sim = make_sim()
    ident = up(sim, uplink)
    v = Visitor(sim)
    sim.wait_for(r"rns: RNS BOOTH open n=1")
    announce(sim, v)
    if busy:
        slow = socket.socket()
        slow.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 2048)
        slow.connect(("127.0.0.1", sim.http_port))
        slow.sendall(b"GET /app.js HTTP/1.1\r\nHost: box\r\n\r\n" * 100)   # and reads none of it
        time.sleep(1.5)             # by now every buffer is full and the server is waiting
    for n in range(64):
        uplink.send(packet_for(ident, n, 180))
    got = []
    with pytest.raises(socket.timeout):
        while True:
            n = number(v.recv(3))
            if n is not None:
                got.append(n)
    if busy:
        slow.close()
    assert got == list(range(64)), f"{64 - len(got)} of 64 lost"


def test_a_visitor_who_vanished_costs_the_others_nothing(make_sim, uplink):
    """Someone walks out of WiFi range with the page open. Their connection looks
    alive, but nothing sent to it is ever taken. The box must notice, let them
    go, and keep serving everyone else meanwhile."""
    sim = make_sim()
    ident = up(sim, uplink)
    gone = Visitor(sim, rcvbuf=2048)
    sim.wait_for(r"rns: RNS BOOTH open n=1")
    announce(sim, gone)             # and from here on they never read a byte
    since = sim.mark()
    stop = time.monotonic() + 60
    n, slowest, closed = 0, 0.0, False
    while time.monotonic() < stop and not closed:
        # About 650 fill every buffer between here and there; then a trickle
        for _ in range(20 if n < 800 else 2):
            uplink.send(packet_for(ident, n, 420))
            n += 1
        slowest = max(slowest, status(sim, timeout=60)[1])
        closed = any("RNS BOOTH close visitors=0" in line for _, line in sim.lines[since:])
        time.sleep(0.1)
    print(f"{n} packets sent, slowest status page {slowest:.2f} s, closed={closed}")
    assert closed, f"after {n} packets the box still holds on to someone who left"
    assert slowest < 2.0, f"the status page took {slowest:.1f} s behind someone who left"
    # and the place they left is free for the next visitor
    v = Visitor(sim)
    sim.wait_for(r"rns: RNS BOOTH open n=2 visitors=1")
    v.close()

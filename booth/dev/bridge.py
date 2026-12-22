# bridge.py - stands in for the box: serves the booth page and pipes each WebSocket into Reticulum.
# Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
"""On the box, every booth WebSocket is one more interface on the transport
node, and each binary frame is one raw Reticulum packet. Here each WebSocket
becomes a TCP connection to an rnsd's TCPServerInterface instead (HDLC-framed,
as RNS's TCP interfaces are), so a transport-enabled rnsd plays the box.

  python bridge.py --rns 127.0.0.1:4965 --port 8080

then open http://127.0.0.1:8080/. Standard library only. The WebSocket side is
the minimum RFC 6455 needs: the handshake, masked client frames, binary
frames out, ping/pong and close."""
import argparse
import asyncio
import base64
import hashlib
import mimetypes
import struct
import sys
import time
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
FLAG, ESC, ESC_MASK = 0x7E, 0x7D, 0x20
MAX_PACKET = 600
ANNOUNCE_MEMORY = 64                # destinations whose last announce is kept for newcomers
ANNOUNCE_MAX_AGE = 6 * 3600         # seconds; older than this isn't "nearby" any more


def hdlc(data):
    data = data.replace(bytes([ESC]), bytes([ESC, ESC ^ ESC_MASK])).replace(bytes([FLAG]), bytes([ESC, FLAG ^ ESC_MASK]))
    return bytes([FLAG]) + data + bytes([FLAG])


async def packets(reader):
    """Yields each HDLC-framed packet from an RNS TCP interface."""
    buf = b""
    while True:
        chunk = await reader.read(4096)
        if not chunk: return
        buf += chunk
        while True:
            s = buf.find(bytes([FLAG]))
            if s < 0: buf = b""; break
            e = buf.find(bytes([FLAG]), s + 1)
            if e < 0: buf = buf[s:]; break
            frame, buf = buf[s + 1:e], buf[e:]
            if frame: yield unhdlc(frame)


def unhdlc(frame):
    return frame.replace(bytes([ESC, FLAG ^ ESC_MASK]), bytes([FLAG])).replace(bytes([ESC, ESC ^ ESC_MASK]), bytes([ESC]))


async def ws_read(reader):
    """One WebSocket message: (opcode, payload). Client frames are masked."""
    b0, b1 = await reader.readexactly(2)
    op, masked, n = b0 & 0x0F, b1 & 0x80, b1 & 0x7F
    if n == 126: n = struct.unpack(">H", await reader.readexactly(2))[0]
    elif n == 127: n = struct.unpack(">Q", await reader.readexactly(8))[0]
    if n > 65536: raise ValueError("frame too large")
    mask = await reader.readexactly(4) if masked else b"\0\0\0\0"
    data = bytearray(await reader.readexactly(n))
    for i in range(n): data[i] ^= mask[i & 3]
    return op, bytes(data)


def ws_frame(op, data):
    n = len(data)
    head = bytes([0x80 | op])
    if n < 126: head += bytes([n])
    elif n < 65536: head += bytes([126]) + struct.pack(">H", n)
    else: head += bytes([127]) + struct.pack(">Q", n)
    return head + data


class Bridge:
    def __init__(self, rns_host, rns_port, verbose):
        self.rns_host, self.rns_port, self.verbose = rns_host, rns_port, verbose
        # The latest announce heard per destination, replayed to each new booth
        # visitor. RNS transport nodes pass on one announce per address per
        # hour (plus 5 extra), so someone who walks up to the booth would
        # otherwise see nobody until people happen to announce again. The real
        # box should do the same from its path table.
        self.announces = {}                 # destination hash -> (time heard, raw packet)

    def remember(self, pkt):
        if len(pkt) < 19 or pkt[0] & 0x03 != 1: return          # not an announce
        dest = pkt[18:34] if pkt[0] & 0x40 else pkt[2:18]       # header type 2 carries a transport ID first
        self.announces.pop(dest, None)
        self.announces[dest] = (time.time(), pkt)
        while len(self.announces) > ANNOUNCE_MEMORY: self.announces.pop(next(iter(self.announces)))

    async def listen(self):
        """A standing connection of the bridge's own, so announces made while
        nobody is on the page are still remembered, as the box's path table would."""
        while True:
            try:
                rr, rw = await asyncio.open_connection(self.rns_host, self.rns_port)
                async for pkt in packets(rr): self.remember(pkt)
            except OSError:
                pass
            await asyncio.sleep(2)

    def recent_announces(self):
        cutoff = time.time() - ANNOUNCE_MAX_AGE
        return [pkt for t, pkt in self.announces.values() if t > cutoff]

    def log(self, *a):
        if self.verbose: print(*a, flush=True)

    async def handle(self, reader, writer):
        try:
            request = await reader.readuntil(b"\r\n\r\n")
        except Exception:
            writer.close(); return
        lines = request.decode("latin-1").split("\r\n")
        method, path, _ = (lines[0].split(" ") + ["", "", ""])[:3]
        headers = {k.strip().lower(): v.strip() for k, _, v in (l.partition(":") for l in lines[1:] if l)}
        if path.split("?")[0] == "/ws" and headers.get("upgrade", "").lower() == "websocket":
            await self.websocket(reader, writer, headers)
        else:
            await self.static(writer, method, path)

    async def static(self, writer, method, path):
        rel = path.split("?")[0].lstrip("/") or "index.html"
        f = (WEB / rel).resolve()
        if WEB not in f.parents and f != WEB or not f.is_file():
            # a captive portal answers every unknown URL with the booth page
            f = WEB / "index.html"
        body = f.read_bytes()
        ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
        if f.suffix in (".js", ".mjs"): ctype = "text/javascript"
        cache = "no-cache" if f.name == "index.html" else "max-age=60"   # as the firmware does
        writer.write(f"HTTP/1.1 200 OK\r\nContent-Type: {ctype}\r\nContent-Length: {len(body)}\r\n"
                     f"Cache-Control: {cache}\r\nConnection: close\r\n\r\n".encode() + (body if method != "HEAD" else b""))
        await writer.drain()
        writer.close()

    async def websocket(self, reader, writer, headers):
        accept = base64.b64encode(hashlib.sha1((headers["sec-websocket-key"] + GUID).encode()).digest()).decode()
        writer.write(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                      f"Sec-WebSocket-Accept: {accept}\r\n\r\n").encode())
        await writer.drain()
        try:
            rr, rw = await asyncio.open_connection(self.rns_host, self.rns_port)
        except OSError as e:
            self.log("can't reach rnsd:", e)
            writer.write(ws_frame(0x8, struct.pack(">H", 1011))); writer.close(); return
        replay = self.recent_announces()
        for pkt in replay: writer.write(ws_frame(0x2, pkt))
        await writer.drain()
        self.log(f"booth client connected; replayed {len(replay)} announces")

        async def up():          # browser -> Reticulum
            while True:
                op, data = await ws_read(reader)
                if op == 0x8: break
                if op == 0x9: writer.write(ws_frame(0xA, data)); continue
                if op == 0x2 and 0 < len(data) <= MAX_PACKET:
                    rw.write(hdlc(data)); await rw.drain()
                    self.log(f"  -> {len(data)} B")

        async def down():        # Reticulum -> browser
            async for pkt in packets(rr):
                writer.write(ws_frame(0x2, pkt)); await writer.drain()
                self.log(f"  <- {len(pkt)} B")

        tasks = [asyncio.create_task(up()), asyncio.create_task(down())]
        try:
            await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        except Exception:
            pass
        for t in tasks: t.cancel()
        for w in (writer, rw):
            try: w.close()
            except Exception: pass
        self.log("booth client left")


async def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--rns", default="127.0.0.1:4965", help="rnsd TCPServerInterface host:port")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("-v", "--verbose", action="store_true")
    a = ap.parse_args()
    h, p = a.rns.rsplit(":", 1)
    bridge = Bridge(h, int(p), a.verbose)
    listener = asyncio.create_task(bridge.listen())
    server = await asyncio.start_server(bridge.handle, a.host, a.port)
    print(f"booth on http://{a.host}:{a.port}/  (Reticulum via {a.rns})", flush=True)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    try: asyncio.run(main())
    except KeyboardInterrupt: sys.exit(0)

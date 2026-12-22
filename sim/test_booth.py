# test_booth.py - the booth on the real firmware: its page from flash, and a visitor messaging the mesh.
# Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
"""The firmware in QEMU is the box. Around it:

    booth/test/talk.mjs --WebSocket--> firmware (QEMU) --uplink--> rnsd (WSL) --> mesh_peer.py

QEMU has no LoRa radio, so the box reaches the mesh through its TCP uplink:
the firmware dials 10.0.2.2:42420 (QEMU's name for this PC), and this test
forwards that port to rnsd in WSL, started by booth/dev/mesh.sh --box-port.
The visitor is Node running the page's own modules; the mesh user is Python
LXMF ("Mesh Echo"), which replies over a link the way Sideband does.

Needs WSL with a Python that has RNS >= 1.6 and LXMF (RNSGW_PY, default
~/mr/venv/bin/python) and Node; skips without them.
"""
from __future__ import annotations

import gzip
import http.client
import json
import os
import re
import shutil
import socket
import subprocess
import threading
import time
from pathlib import Path

import pytest

from boardsim import FW_BUILD, Sim, find_qemu
from devices import Board

HERE = Path(__file__).resolve().parent
BOOTH = HERE.parent / "booth"
UPLINK_PORT = 42420      # CONFIG_GW_UPLINK_PORT in firmware/sdkconfig.qemu
MESH_BASE = 18400        # mesh.sh --port; clear of the e2e test's 18080-18201
BOX_PORT = 18450         # rnsd's port for the box's uplink, in WSL


def wsl_path(p: Path) -> str:
    drive, rest = str(p.resolve()).split(":", 1)
    return f"/mnt/{drive.lower()}{rest.replace(chr(92), '/')}"


def have_wsl() -> bool:
    if os.name != "nt":
        return True
    try:
        return subprocess.run(["wsl", "-e", "true"], capture_output=True, timeout=30).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


class Forwarder:
    """127.0.0.1:UPLINK_PORT on this PC -> rnsd in WSL. WSL doesn't forward
    its ports to Windows here, but Windows can reach WSL's own address."""

    def __init__(self, target: tuple[str, int]):
        self.target = target
        self.srv = socket.socket()
        self.srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.srv.bind(("127.0.0.1", UPLINK_PORT))   # fails if something else holds it: told below
        self.srv.listen(4)
        self.connections = 0
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self):
        while True:
            try:
                a, _ = self.srv.accept()
            except OSError:
                return
            try:
                b = socket.create_connection(self.target, timeout=5)
            except OSError:
                a.close()
                continue
            # The timeout was for connecting only. Left on, 5 s of quiet would
            # end the pipe and drop the box's uplink (it did, every 5 s)
            b.settimeout(None)
            self.connections += 1
            for x, y in ((a, b), (b, a)):
                threading.Thread(target=self._pipe, args=(x, y), daemon=True).start()

    @staticmethod
    def _pipe(src, dst):
        try:
            while data := src.recv(4096):
                dst.sendall(data)
        except OSError:
            pass
        for s in (src, dst):
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def close(self):
        self.srv.close()


class Mesh:
    """booth/dev/mesh.sh in WSL: rnsd waiting for the box, and Mesh Echo beyond it."""

    def __init__(self):
        py = os.environ.get("RNSGW_PY", "")
        env = f"RNSGW_PY={py} " if py else ""
        # Announce often enough that the box, which joins after the peer's
        # first announce, still hears one soon (rnsd lets 5 extra through per hour)
        loglevel = os.environ.get("BOOTH_RNS_LOGLEVEL")
        if loglevel:
            env += f"BOOTH_RNS_LOGLEVEL={loglevel} "
        env += "MESH_PEER_ARGS='--announce-every 20' "
        cmd = (f"{env}bash '{wsl_path(BOOTH / 'dev' / 'mesh.sh')}' --reply direct --port {MESH_BASE} "
               f"--box-port {BOX_PORT} --exit-with-stdin")
        self.proc = subprocess.Popen(["wsl", "-e", "bash", "-c", cmd] if os.name == "nt" else ["bash", "-c", cmd],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                     text=True, encoding="utf-8", errors="replace")
        self.events: list[dict] = []
        self.lines: list[str] = []
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        for line in self.proc.stdout:
            line = line.strip()
            self.lines.append(line)
            if line.startswith("READY "):
                self.events.append({"event": "READY", "address": line[6:]})
            else:
                try:
                    self.events.append(json.loads(line))
                except ValueError:
                    pass

    def wait(self, pred, timeout: float, what: str) -> dict:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            for e in self.events:
                if pred(e):
                    return e
            if self.proc.poll() is not None:
                break
            time.sleep(0.1)
        raise TimeoutError(f"no {what} within {timeout}s; mesh said:\n" + "\n".join(self.lines[-30:]))

    def stop(self):
        try:
            self.proc.stdin.close()
            self.proc.wait(10)
        except (OSError, subprocess.TimeoutExpired):
            self.proc.kill()


@pytest.fixture(scope="module")
def rig(tmp_path_factory):
    if not find_qemu():
        pytest.skip("qemu-system-xtensa not installed")
    if not (FW_BUILD / "flash.bin").exists():
        pytest.skip("firmware not built: python firmware/build.py qemu")
    if not shutil.which("node"):
        pytest.skip("node not installed")
    if not have_wsl():
        pytest.skip("no WSL for the Python RNS side")
    wsl_ip = "127.0.0.1"
    if os.name == "nt":
        out = subprocess.run(["wsl", "-e", "hostname", "-I"], capture_output=True, text=True, timeout=30)
        wsl_ip = out.stdout.split()[0]
    try:
        fwd = Forwarder((wsl_ip, BOX_PORT))
    except OSError as e:
        pytest.skip(f"port {UPLINK_PORT} is taken on this PC ({e}); the emulator's uplink needs it")
    mesh = Mesh()
    sim = Sim(tmp_path_factory.mktemp("booth"), Board())
    sim.start()
    try:
        ready = mesh.wait(lambda e: e["event"] == "READY", 90, "the mesh peer")
        sim.wait_for(r"rns: RNS NODE up", timeout=120)
        sim.wait_for(r"rns: RNS UPLINK connected", timeout=60)
        sim.wait_for(r"gw: NET booth page: \d+ files", timeout=30)
        yield {"sim": sim, "mesh": mesh, "peer": ready["address"], "fwd": fwd}
    finally:
        sim.stop()
        mesh.stop()
        fwd.close()


def get(sim: Sim, path: str, headers: dict | None = None):
    c = http.client.HTTPConnection("127.0.0.1", sim.http_port, timeout=10)
    c.request("GET", path, headers=headers or {})
    r = c.getresponse()
    body = r.read()
    c.close()
    return r, body


def status(sim: Sim) -> dict:
    r, body = get(sim, "/status")
    assert r.status == 200
    return json.loads(body)


def test_the_node_starts_with_a_new_identity_and_joins_the_uplink(rig):
    sim = rig["sim"]
    m = sim.wait_for(r"rns: RNS NODE identity=([0-9a-f]{32}) (new|stored)", timeout=5)
    assert m.group(2) == "new", "a fresh flash has no identity yet"
    s = status(sim)["rns"]
    assert s["running"] and s["uplink"]
    assert s["identity"] == m.group(1)


def test_the_page_comes_from_flash_gzipped_and_revalidates(rig):
    sim = rig["sim"]
    r, body = get(sim, "/")
    assert r.status == 200
    assert r.getheader("Content-Encoding") == "gzip"
    assert r.getheader("Content-Type").startswith("text/html")
    assert gzip.decompress(body) == (BOOTH / "web" / "index.html").read_bytes()
    etag = r.getheader("ETag")
    assert etag and r.getheader("Cache-Control") == "no-cache"

    r, body = get(sim, "/", {"If-None-Match": etag})
    assert r.status == 304 and body == b""

    # Module scripts only run if they're served as JavaScript; the query is ignored
    r, body = get(sim, "/rns/client.js?v=1")
    assert r.status == 200 and r.getheader("Content-Type").startswith("text/javascript")
    assert gzip.decompress(body) == (BOOTH / "web" / "rns" / "client.js").read_bytes()
    # and a phone's stamp workers don't each ask for them again
    assert r.getheader("Cache-Control") == "max-age=60"


def test_unknown_paths_and_portal_probes_go_to_the_booth(rig):
    for path in ("/generate_204", "/hotspot-detect.html", "/booth.json", "/a/b/c"):
        r, _ = get(rig["sim"], path)
        assert r.status == 302, path
        assert r.getheader("Location") == "/", path


def test_a_visitor_messages_a_mesh_user_through_the_firmware(rig):
    sim, mesh, peer = rig["sim"], rig["mesh"], rig["peer"]
    # The box should have heard Mesh Echo announce, so it can replay it
    deadline = time.monotonic() + 60
    while status(sim)["rns"]["announces_heard"] < 1:
        assert time.monotonic() < deadline, "the box never heard the mesh peer announce"
        time.sleep(1)

    since = sim.mark()
    r = subprocess.run(["node", str(BOOTH / "test" / "talk.mjs"), "--ws", f"ws://127.0.0.1:{sim.http_port}/ws",
                        "--peer", peer, "--expect-replay", "--reply-method", "link"],
                       capture_output=True, text=True, timeout=400)
    events = {}
    for line in r.stdout.splitlines():
        try:
            e = json.loads(line)
            events[e["event"]] = e
        except ValueError:
            pass
    box = "\n".join(l for _, l in sim.lines[since:] if " rns: " in l or "RNS" in l)
    assert r.returncode == 0, f"visitor said:\n{r.stdout}{r.stderr}\nbox said:\n{box}\nmesh said:\n" + \
        "\n".join(mesh.lines[-20:])

    # The box replayed the peer to the new visitor. Mesh Echo -> rnsd -> box ->
    # visitor is 3 hops, the same count a live announce would have arrived with
    assert events["replay"]["heard"] and events["replay"]["hops"] == 3
    assert re.search(r"RNS BOOTH open n=\d+ visitors=1 replay=[1-9]", box), box
    got = mesh.wait(lambda e: e["event"] == "message", 10, "the peer to get the message")
    assert got["content"] == "hello from the booth, via the firmware"
    assert got["signature_validated"], "the peer heard the visitor's announce through the box"
    mesh.wait(lambda e: e["event"] == "reply_delivered", 30, "the peer to see the visitor's proof")
    assert events["echo"]["verified"] and events["echo"]["from"] == "Mesh Echo"
    sim.wait_for(r"rns: RNS BOOTH close visitors=0", timeout=10, since=since)


def test_the_identity_survives_a_power_cycle(rig):
    sim = rig["sim"]
    first = status(sim)["rns"]["identity"]
    since = sim.mark()
    sim.set(switch_on=False)
    sim.wait_for(r"gw: SHUTDOWN safe", timeout=20, since=since)
    sim.set(switch_on=True)
    m = sim.wait_for(r"rns: RNS NODE identity=([0-9a-f]{32}) (new|stored)", timeout=120, since=since)
    assert m.groups() == (first, "stored")
    sim.wait_for(r"rns: RNS UPLINK connected", timeout=60, since=since)

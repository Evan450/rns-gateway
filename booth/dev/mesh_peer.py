# mesh_peer.py - an LXMF user on the far side of the box, for the booth's end-to-end tests.
# Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
"""Plays someone on the mesh with Sideband: a stock LXMF router on its own RNS
instance, connected to the stand-in box over TCP, so the booth sees it two
hops away. It answers every message with "echo: <text>", delivered the way
Sideband would (--reply direct, over a link) or as one packet
(--reply opportunistic), and prints one JSON line per event on stdout."""
import argparse
import faulthandler
import json
import os
import signal
import sys
import tempfile
import threading
import time
from pathlib import Path

import RNS
import LXMF


def say(**kw):
    print(json.dumps(kw), flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--box", default="127.0.0.1:4966")
    ap.add_argument("--reply", choices=["direct", "opportunistic", "none"], default="direct")
    ap.add_argument("--name", default="Mesh Echo")
    ap.add_argument("--stamp-cost", type=float, default=None)
    ap.add_argument("--announce-every", type=float, default=3600, help="seconds between announces")
    a = ap.parse_args()

    cfg = tempfile.mkdtemp(prefix="booth-peer-")
    host, port = a.box.rsplit(":", 1)
    Path(cfg, "config").write_text(
        "[reticulum]\n  enable_transport = No\n  share_instance = No\n[logging]\n  loglevel = 2\n"
        f"[interfaces]\n  [[Box]]\n    type = TCPClientInterface\n    enabled = yes\n    target_host = {host}\n    target_port = {port}\n")
    RNS.Reticulum(configdir=cfg)
    identity = RNS.Identity()
    router = LXMF.LXMRouter(identity=identity, storagepath=tempfile.mkdtemp(prefix="booth-peer-lxmf-"))
    dest = router.register_delivery_identity(identity, display_name=a.name, stamp_cost=a.stamp_cost)

    def on_message(m):
        src = m.source_hash
        say(event="message", content=m.content_as_string(), title=m.title_as_string(),
            source=RNS.hexrep(src, delimit=False), signature_validated=m.signature_validated,
            method={LXMF.LXMessage.DIRECT: "direct", LXMF.LXMessage.OPPORTUNISTIC: "opportunistic"}.get(m.method, str(m.method)))
        if a.reply == "none": return
        threading.Thread(target=reply_to, args=(m,), daemon=True).start()

    def reply_to(m):
        src = m.source_hash
        source_identity = RNS.Identity.recall(src)
        if source_identity is None:
            # A message can outrun its sender's announce. LXMF clients then ask
            # the network for the sender's path, which brings its key, so do the same
            RNS.Transport.request_path(src)
            for _ in range(150):
                time.sleep(0.1)
                if (source_identity := RNS.Identity.recall(src)) is not None: break
        if source_identity is None:
            say(event="reply_failed", reason="sender's key never arrived, even after asking for its path")
            return
        out = RNS.Destination(source_identity, RNS.Destination.OUT, RNS.Destination.SINGLE, "lxmf", "delivery")
        method = LXMF.LXMessage.DIRECT if a.reply == "direct" else LXMF.LXMessage.OPPORTUNISTIC
        reply = LXMF.LXMessage(out, dest, "echo: " + m.content_as_string(), "", desired_method=method)
        reply.try_propagation_on_fail = False
        reply.register_delivery_callback(lambda r: say(event="reply_delivered", method=a.reply))
        reply.register_failed_callback(lambda r: say(event="reply_failed", reason="delivery failed", method=a.reply))
        router.handle_outbound(reply)
        say(event="reply_sent", method=a.reply)

    router.register_delivery_callback(on_message)

    # An announce sent before the TCP interface is up goes nowhere
    for _ in range(100):
        if any(getattr(i, "online", False) for i in RNS.Transport.interfaces): break
        time.sleep(0.1)

    def announcer():
        # An exception here used to end the thread without a word, and the
        # peer went quiet for good; report it and keep announcing
        while True:
            try: dest.announce(app_data=router.get_announce_app_data(dest.hash))
            except Exception as e: say(event="announce_error", error=repr(e))
            # RNS 1.6 transport nodes pass on one announce per address per hour
            # (DEFAULT_AR_TARGET) plus 5 extra, then block the rest. This peer
            # used to announce every 15 s, and the box went quiet after about two
            # minutes, which looked like a hang. Announce like a real client.
            time.sleep(a.announce_every)

    threading.Thread(target=announcer, daemon=True).start()
    # Ready means announced. announce() only queues it: RNS 1.6 first mines a
    # stamp in the background, which took 0 to 20 s here (mean 7.6 of 14), and
    # sends it then. A visitor who came sooner had nothing replayed to them.
    while dest.stamp is None: time.sleep(0.05)
    say(event="ready", address=RNS.hexrep(dest.hash, delimit=False), name=a.name)
    signal.signal(signal.SIGTERM, lambda *_: os._exit(0))
    # kill -USR1 <pid> writes every thread's stack here, for finding a hang
    faulthandler.register(signal.SIGUSR1, file=open(f"/tmp/mesh_peer_{os.getpid()}.stacks", "w"), all_threads=True)
    while True:
        time.sleep(1)


if __name__ == "__main__":
    try: main()
    except KeyboardInterrupt: os._exit(0)

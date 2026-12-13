#!/bin/bash
# mesh.sh - a small Reticulum network for the booth: stand-in box, a mesh user, and the page.
# Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
#
#   booth page --WebSocket--> bridge.py --TCP--> rnsd (transport: "the box") --TCP--> mesh_peer.py
#
# With --box-port N there is no bridge: the real firmware is the box, and its
# uplink joins rnsd on port N, on every interface (sim/test_booth.py does this):
#   booth page --WebSocket--> firmware in QEMU --TCP--> rnsd --TCP--> mesh_peer.py
#
# Usage: bash mesh.sh [--reply direct|opportunistic|none] [--port 8080] [--bind 0.0.0.0] [--box-port N]
# Needs a Python with RNS >= 1.6 and LXMF: set RNSGW_PY, default ~/mr/venv/bin/python.
# Prints the peer's JSON events and "READY <address>" once everything is up.
# MESH_PEER_ARGS adds options for mesh_peer.py (e.g. "--announce-every 20").
# BOOTH_RNS_LOGLEVEL=7 makes the box log everything to $BOX/rnsd.log (default 2).
# The box runs under faulthandler: kill -ABRT <rnsd pid> writes every thread's stack to rnsd.log.
# Ctrl-C (or SIGTERM) stops all of it.
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
PY=${RNSGW_PY:-$HOME/mr/venv/bin/python}
RNSD=$(dirname "$PY")/rnsd
REPLY=direct; PORT=8080; BIND=127.0.0.1; STDIN_EXIT=0; BOX_PORT=
while [ $# -gt 0 ]; do
  case $1 in
    --reply) REPLY=$2; shift 2 ;;
    --port) PORT=$2; shift 2 ;;
    --bind) BIND=$2; shift 2 ;;
    --box-port) BOX_PORT=$2; shift 2 ;;
    --exit-with-stdin) STDIN_EXIT=1; shift ;;   # for tests: stop when the caller goes away
    *) echo "unknown option $1" >&2; exit 2 ;;
  esac
done
BOOTH_PORT=$((PORT + 100)); MESH_PORT=$((PORT + 101)); BOOTH_IP=127.0.0.1
[ -n "$BOX_PORT" ] && { BOOTH_PORT=$BOX_PORT; BOOTH_IP=0.0.0.0; }
BOX=$(mktemp -d /tmp/booth-box.XXXX)
cat > "$BOX/config" <<EOF
[reticulum]
  enable_transport = Yes
  share_instance = No
[logging]
  loglevel = ${BOOTH_RNS_LOGLEVEL:-2}
[interfaces]
  [[Booth]]
    type = TCPServerInterface
    enabled = yes
    listen_ip = $BOOTH_IP
    listen_port = $BOOTH_PORT
  [[Mesh]]
    type = TCPServerInterface
    enabled = yes
    listen_ip = 127.0.0.1
    listen_port = $MESH_PORT
EOF
pids=()
cleanup() {
  for p in "${pids[@]}"; do kill "$p" 2>/dev/null; done
  pkill -f "mesh_peer.py --box 127.0.0.1:$MESH_PORT" 2>/dev/null
  wait 2>/dev/null; rm -rf "$BOX"
}
trap cleanup EXIT INT TERM

PYTHONUNBUFFERED=1 "$PY" -X faulthandler "$RNSD" --config "$BOX" > "$BOX/rnsd.log" 2>&1 & pids+=($!)
up=0
for _ in $(seq 100); do (exec 4<>/dev/tcp/127.0.0.1/$MESH_PORT) 2>/dev/null && { up=1; break; }; sleep 0.2; done
[ $up = 1 ] || { echo '{"event": "error", "reason": "rnsd did not start"}'; cat "$BOX/rnsd.log"; exit 1; }
[ -z "$BOX_PORT" ] && { "$PY" -u "$HERE/bridge.py" --rns 127.0.0.1:$BOOTH_PORT --host "$BIND" --port "$PORT" > "$BOX/bridge.log" 2>&1 & pids+=($!); }
"$PY" -u "$HERE/mesh_peer.py" --box 127.0.0.1:$MESH_PORT --reply "$REPLY" ${MESH_PEER_ARGS:-} | while read -r line; do
  echo "$line"
  case $line in *'"event": "ready"'*) addr=${line#*\"address\": \"}; echo "READY ${addr%%\"*}" ;; esac
done &
pids+=($!)
# A background job's stdin is /dev/null, so watch a copy made by the main shell (fd 3)
exec 3<&0
[ $STDIN_EXIT = 1 ] && { cat <&3 > /dev/null; kill -TERM $$; } &
wait

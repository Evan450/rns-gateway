#!/bin/bash
# run.sh - live interop: our microReticulum (pins + patches) against Python RNS, on Linux or WSL.
# Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
#
# Builds exactly what the firmware builds (third_party/fetch.py, same commits,
# same patches) natively, runs microReticulum's own unit tests, then its four
# live scenarios against the Python reference over loopback UDP:
#   packet    DATA both ways; Python must accept our proof-of-work-stamped announce
#   link      link set-up and two-pass teardown, both directions
#   request   Link::request("/echo") round trip
#   resource  a full Resource transfer over a link
#
# Needs: git, cmake, g++, python3 with venv (Ubuntu: apt install cmake g++
# python3-venv). Work goes in $RNSGW_INTEROP_DIR (default ~/rnsgw-interop).
#   bash run.sh                 # against RNS 1.6.2
#   RNS_VERSION=1.6.3 bash run.sh
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
FW=$(cd "$HERE/../.." && pwd)
WORK=${RNSGW_INTEROP_DIR:-$HOME/rnsgw-interop}
RNS_VERSION=${RNS_VERSION:-1.6.2}
T=${INTEROP_TIMEOUT_S:-180}     # mining a full-cost announce stamp can take minutes
mkdir -p "$WORK"

python3 "$FW/third_party/fetch.py" --dest "$WORK/src"
S=$WORK/src
test -d "$WORK/venv" || python3 -m venv "$WORK/venv"
"$WORK/venv/bin/pip" install -q "rns==$RNS_VERSION"
export PATH="$WORK/venv/bin:$PATH"
echo "Python RNS $(python3 -c 'import RNS; print(RNS.__version__)')"

cmake -S "$S/microReticulum" -B "$WORK/build" -DCMAKE_BUILD_TYPE=Release \
    -DRNS_CRYPTO_SOURCE_DIR="$S/Crypto" -DRNS_MICROSTORE_SOURCE_DIR="$S/microStore" \
    -DRNS_MSGPACK_SOURCE_DIR="$S/MsgPack" -DRNS_ARXCONTAINER_SOURCE_DIR="$S/ArxContainer" \
    -DRNS_ARXTYPETRAITS_SOURCE_DIR="$S/ArxTypeTraits" -DRNS_DEBUGLOG_SOURCE_DIR="$S/DebugLog" \
    -DRNS_ARDUINOJSON_SOURCE_DIR="$S/ArduinoJson" > "$WORK/cmake.log" 2>&1 \
    || { tail -20 "$WORK/cmake.log"; exit 1; }
cmake --build "$WORK/build" -j"$(nproc)" > "$WORK/build.log" 2>&1 \
    || { grep -m20 -E 'error' "$WORK/build.log"; exit 1; }

echo "== microReticulum unit tests"
(cd "$WORK/build" && ctest -j4 --timeout 600 | tail -3)

echo "== live scenarios against Python RNS (up to ${T}s each)"
fail=0
R=$S/microReticulum
mkdir -p "$WORK/logs"
for s in run_packet_exchange run_link_lifecycle run_request_response run_resource_transfer; do
    name=$(grep -o 'test_interop/[a-z_]*/\.pio/build/native17/program' "$R/test_interop/$s.sh" | head -1 | cut -d/ -f2)
    # Upstream's drivers expect a PlatformIO build and a fixed Python path;
    # point them at this CMake build and the venv, and line-buffer the C++ side
    # so a failure leaves a log.
    python3 - "$R" "$WORK/build/test_interop/$name" "$s" "$WORK/logs" <<'EOF'
import sys
repo, binary, s, out = sys.argv[1:]
t = open(f"{repo}/test_interop/{s}.sh").read()
name = binary.rsplit("/", 1)[1]
for a, b in ((f'$REPO_ROOT/test_interop/{name}/.pio/build/native17/program', binary),
             ('PY_RNS="${PY_RNS:-/Users/chad/python/Reticulum-latest}"', 'PY_RNS="${PY_RNS:-}"'),
             ('REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"', f'REPO_ROOT="{repo}"'),
             ('\n"$SENDER" >', '\nstdbuf -oL -eL "$SENDER" >')):
    assert a in t, (s, a)
    t = t.replace(a, b)
open(f"{out}/{s}.sh", "w").write(t)
EOF
    if (cd "$WORK" && TIMEOUT_S=$T timeout $((T * 2 + 60)) bash "$WORK/logs/$s.sh" > "$WORK/logs/$s.log" 2>&1); then
        echo "PASS ${s#run_}"
    else
        echo "FAIL ${s#run_} (log: $WORK/logs/$s.log)"; fail=1
    fi
done
exit $fail

#!/usr/bin/env bash
# Rebuild the attachments that fit every box. Their fit against each box is
# checked by that box's own build.sh (../enclosure, ../hardcase, ../indoor).
set -u
cd "$(dirname "$0")"
OSC="${OPENSCAD:-$HOME/Applications/OpenSCAD-2026.11.12-x86-64/openscad.com}"
mkdir -p stl
fail=0
for p in pole wall; do
  "$OSC" --backend=manifold -D "part=\"$p\"" -o "stl/$p.stl" mount.scad >/dev/null 2>&1 \
    && echo "stl  $p" || { echo "FAIL stl $p"; fail=1; }
done
exit $fail

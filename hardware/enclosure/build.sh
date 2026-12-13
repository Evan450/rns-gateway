#!/usr/bin/env bash
# Rebuild the enclosure's STLs and run its interference checks.
#   ./build.sh          everything
#   ./build.sh stl      just the printable parts
#   ./build.sh check    just the checks (needs both boards' .kicad_pcb and KiCad)
set -u
cd "$(dirname "$0")"
OSC="${OPENSCAD:-$HOME/Applications/OpenSCAD-2026.11.12-x86-64/openscad.com}"
KCLI="${KICAD_CLI:-$LOCALAPPDATA/Programs/KiCad/10.0/bin/kicad-cli.exe}"
what="${1:-all}"
mkdir -p stl .check
fail=0

if [ "$what" = all ] || [ "$what" = stl ]; then
  for p in base lid plunger boot bumper stand; do
    "$OSC" --backend=manifold -D "part=\"$p\"" -o "stl/$p.stl" case.scad >/dev/null 2>&1 \
      && echo "stl  $p" || { echo "FAIL stl $p"; fail=1; }
  done
  # the long-life build's cell cradle and its pins (both cases use it)
  "$OSC" --backend=manifold -o stl/cradle.stl cradle.scad >/dev/null 2>&1 \
    && echo "stl  cradle" || { echo "FAIL stl cradle"; fail=1; }
fi

if [ "$what" = all ] || [ "$what" = check ]; then
  "$KCLI" pcb export stl --subst-models --force -o .check/carrier.stl ../carrier/carrier.kicad_pcb >/dev/null 2>&1 \
    || { echo "FAIL could not export the carrier mesh"; exit 1; }
  "$KCLI" pcb export stl --subst-models --force -o .check/indicator.stl ../indicator/indicator.kicad_pcb >/dev/null 2>&1     || { echo "FAIL could not export the indicator mesh"; exit 1; }
  refs=$(py -3.13 ../tools/refs_except.py ../carrier/carrier.kicad_pcb BT1) \
    && "$KCLI" pcb export stl --subst-models --force --component-filter "$refs" -o .check/carrier_nobt1.stl \
       ../carrier/carrier.kicad_pcb >/dev/null 2>&1 \
    || { echo "FAIL could not export the carrier mesh without BT1"; exit 1; }
  for c in carrier_base carrier_lid cell_lid cell_base heltec_base j1_base j1_lid lid_base \
           ind_lid ind_base ind_contents plunger_lid plunger_ind sma_base sma_contents \
           swing15_base swing45_base swing90_base swing135_base swing15_contents \
           swing45_contents swing90_contents swing135_contents bumper_hinge antenna_bumper \
           antenna_case sdcard_access cradle_parts cradle_case cradle_cell tab_paths \
           pole_box wall_box stand_box stand_ports lock_screw bumpers_socket; do
    out=$("$OSC" --backend=manifold -D "check=\"$c\"" -o ".check/$c.stl" fit.scad 2>&1)
    # an unknown module or a file that won't open renders empty too: that's a broken check, not a pass
    if echo "$out" | grep -q "Ignoring unknown\|Can't open"; then
      echo "FAIL $c: the check itself is broken:"; echo "$out" | grep "Ignoring unknown\|Can't open" | head -3; fail=1
    elif echo "$out" | grep -q "Current top level object is empty"; then
      echo "ok   $c"
    elif [ -f ".check/$c.stl" ] && vol=$(py -3.13 stl_volume.py ".check/$c.stl")          && py -3.13 -c "import sys; sys.exit(0 if float('$vol') < 0.01 else 1)"; then
      echo "ok   $c (faces touch, overlap volume $vol mm3)"
    else
      echo "FAIL $c: parts overlap by ${vol:-?} mm3 (see .check/$c.stl)"; fail=1
    fi
  done
fi
exit $fail

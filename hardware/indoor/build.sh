#!/usr/bin/env bash
# Rebuild the indoor box's STLs and run its interference checks.
#   ./build.sh          everything
#   ./build.sh stl      just the printable parts
#   ./build.sh check    just the checks (needs both boards' .kicad_pcb and KiCad)
set -u
cd "$(dirname "$0")"
OSC="${OPENSCAD:-$HOME/Applications/OpenSCAD-2026.11.12-x86-64/openscad.com}"
KCLI="${KICAD_CLI:-$LOCALAPPDATA/Programs/KiCad/10.0/bin/kicad-cli.exe}"
VOL="../enclosure/stl_volume.py"
what="${1:-all}"
mkdir -p stl .check
fail=0

if [ "$what" = all ] || [ "$what" = stl ]; then
  # the plunger and boot are the outdoor case's (../enclosure/stl/); the boot is optional indoors
  for p in ibase ilid istand; do
    "$OSC" --backend=manifold -D "part=\"$p\"" -o "stl/$p.stl" indoor.scad >/dev/null 2>&1 \
      && echo "stl  $p" || { echo "FAIL stl $p"; fail=1; }
  done
fi

if [ "$what" = all ] || [ "$what" = check ]; then
  "$KCLI" pcb export stl --subst-models --force -o .check/carrier.stl ../carrier/carrier.kicad_pcb >/dev/null 2>&1 \
    || { echo "FAIL could not export the carrier mesh"; exit 1; }
  "$KCLI" pcb export stl --subst-models --force -o .check/indicator.stl ../indicator/indicator.kicad_pcb >/dev/null 2>&1 \
    || { echo "FAIL could not export the indicator mesh"; exit 1; }
  refs=$(py -3.13 ../tools/refs_except.py ../carrier/carrier.kicad_pcb BT1) \
    && "$KCLI" pcb export stl --subst-models --force --component-filter "$refs" -o .check/carrier_nobt1.stl \
       ../carrier/carrier.kicad_pcb >/dev/null 2>&1 \
    || { echo "FAIL could not export the carrier mesh without BT1"; exit 1; }
  for c in carrier_base carrier_lid cell_base cell_lid heltec_base j1_base j1_lid lid_base \
           ind_lid ind_base plunger_lid plunger_ind sma_base sma_contents antenna_case \
           sdcard_access usb_base usb_contents screws_base screws_lid screws_contents \
           cradle_case tab_paths stand_box stand_cable stand_screw stand_antenna; do
    out=$("$OSC" --backend=manifold -D "check=\"$c\"" -o ".check/$c.stl" fit.scad 2>&1)
    # an unknown module or a file that won't open renders empty too: that's a broken check, not a pass
    if echo "$out" | grep -q "Ignoring unknown\|Can't open"; then
      echo "FAIL $c: the check itself is broken:"; echo "$out" | grep "Ignoring unknown\|Can't open" | head -3; fail=1
    elif echo "$out" | grep -q "Current top level object is empty"; then
      echo "ok   $c"
    elif [ -f ".check/$c.stl" ] && vol=$(py -3.13 "$VOL" ".check/$c.stl") \
         && py -3.13 -c "import sys; sys.exit(0 if float('$vol') < 0.01 else 1)"; then
      echo "ok   $c (faces touch, overlap volume $vol mm3)"
    else
      echo "FAIL $c: parts overlap by ${vol:-?} mm3 (see .check/$c.stl)"; fail=1
    fi
  done
fi
exit $fail

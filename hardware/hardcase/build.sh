#!/usr/bin/env bash
# Rebuild the hard case's printed parts and run its interference checks.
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
  for p in tray retainer bracket stand template_end template_side template_lid; do
    "$OSC" --backend=manifold -D "part=\"$p\"" -o "stl/$p.stl" hardcase.scad >/dev/null 2>&1 \
      && echo "stl  $p" || { echo "FAIL stl $p"; fail=1; }
  done
fi

if [ "$what" = all ] || [ "$what" = check ]; then
  for b in carrier indicator; do
    "$KCLI" pcb export stl --subst-models --force -o ".check/$b.stl" "../$b/$b.kicad_pcb" >/dev/null 2>&1 \
      || { echo "FAIL could not export the $b mesh"; exit 1; }
  done
  refs=$(py -3.13 ../tools/refs_except.py ../carrier/carrier.kicad_pcb BT1) \
    && "$KCLI" pcb export stl --subst-models --force --component-filter "$refs" -o .check/carrier_nobt1.stl \
       ../carrier/carrier.kicad_pcb >/dev/null 2>&1 \
    || { echo "FAIL could not export the carrier mesh without BT1"; exit 1; }
  for c in tray_case retainer_case tray_retainer carrier_tray carrier_retainer cell_tray cell_retainer \
           heltec_tray heltec_retainer j1_parts ind_tray ind_others button_all ports_all \
           sw2_access cradle_parts cradle_case cradle_cell tab_paths \
           pole_bracket wall_bracket stand_case lock_screw nut_paths bolts_bracket; do
    rm -f ".check/$c.stl"
    out=$("$OSC" --backend=manifold -D "check=\"$c\"" -o ".check/$c.stl" fit.scad 2>&1)
    # an unknown module or a file that won't open renders empty too: that's a broken check, not a pass
    if echo "$out" | grep -q "Ignoring unknown\|Can't open"; then
      echo "FAIL $c: the check itself is broken:"; echo "$out" | grep "Ignoring unknown\|Can't open" | head -3; fail=1
    elif echo "$out" | grep -q "Current top level object is empty"; then
      echo "ok   $c"
    elif [ -f ".check/$c.stl" ] && vol=$(py -3.13 ../enclosure/stl_volume.py ".check/$c.stl") \
         && py -3.13 -c "import sys; sys.exit(0 if float('$vol') < 0.01 else 1)"; then
      echo "ok   $c (faces touch, overlap volume $vol mm3)"
    else
      echo "FAIL $c: parts overlap by ${vol:-?} mm3 (see .check/$c.stl)"; fail=1
    fi
  done
fi
exit $fail

#!/bin/sh
# Regenerate everything: schematic, board, routing, checks, JLCPCB files.
set -e
cd "$(dirname "$0")"
K=/Applications/KiCad/KiCad.app/Contents
CLI=$K/MacOS/kicad-cli; PY=$K/Frameworks/Python.framework/Versions/Current/bin/python3
python3 gen_schematic.py
$CLI sch erc --severity-error --exit-code-violations -o erc.rpt siggen-adapter.kicad_sch
$CLI sch export netlist --format kicadxml -o net.xml siggen-adapter.kicad_sch
$PY gen_pcb.py
$PY route.py
$CLI pcb drc -o drc.rpt siggen-adapter.kicad_pcb
$PY jlcpcb.py

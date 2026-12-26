#!/usr/bin/env python3
"""Write the JLCPCB order files to jlcpcb/: gerber zip, BOM and CPL.

Run with KiCad's bundled Python, after gen_pcb.py and route.py:

    /Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3 jlcpcb.py

The board is top-side only, so JLCPCB can build it as Economic assembly.
"""

import csv
import os
import shutil
import subprocess
import xml.etree.ElementTree as ET
import zipfile

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
PCB = os.path.join(HERE, "siggen-adapter.kicad_pcb")
OUT = os.path.join(HERE, "jlcpcb")
CLI = "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli"


# Through-hole connectors: solder by hand.
HAND = {"J1", "J2", "J3", "J4", "J5"}

LAYERS = "F.Cu,B.Cu,F.Paste,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts"


def gerbers():
    gdir = os.path.join(OUT, "gerber")
    shutil.rmtree(gdir, ignore_errors=True)
    os.makedirs(gdir)
    subprocess.run([CLI, "pcb", "export", "gerbers", "--layers", LAYERS,
                    "--subtract-soldermask", "--no-x2", "-o", gdir + "/", PCB], check=True)
    subprocess.run([CLI, "pcb", "export", "drill", "--excellon-separate-th",
                    "-o", gdir + "/", PCB], check=True)
    with zipfile.ZipFile(os.path.join(OUT, "siggen-adapter-gerbers.zip"), "w") as z:
        for f in sorted(os.listdir(gdir)):
            if not f.endswith(".gbrjob"):
                z.write(os.path.join(gdir, f), f)


def bom():
    root = ET.parse(os.path.join(HERE, "net.xml")).getroot()
    board = pcbnew.LoadBoard(PCB)
    dnp = {fp.GetReference() for fp in board.GetFootprints() if fp.IsDNP()}
    groups = {}
    for c in root.find("components"):
        ref = c.get("ref")
        if ref in HAND or ref in dnp:
            continue
        lcsc = next((f.text for f in c.find("fields") if f.get("name") == "LCSC"), None)
        if not lcsc:
            raise SystemExit("no LCSC field on " + ref)
        key = (c.find("value").text, c.find("footprint").text.split(":")[1], lcsc)
        groups.setdefault(key, []).append(ref)
    with open(os.path.join(OUT, "bom.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Comment", "Designator", "Footprint", "LCSC Part #"])
        for (value, fp, lcsc), refs in sorted(groups.items(), key=lambda g: natural(g[1][0])):
            w.writerow([value, ",".join(sorted(refs, key=natural)), fp, lcsc])


def cpl():
    # JLCPCB centres its part models on the pad pattern, while some
    # footprints have their origin elsewhere (the jack's at its front face,
    # USB-C's at the receptacle opening). So place every part at the centre of
    # its pads' bounding box.
    board = pcbnew.LoadBoard(PCB)
    rows = []
    for fp in board.GetFootprints():
        ref = fp.GetReference()
        if ref in HAND or fp.IsDNP() or fp.GetAttributes() & pcbnew.FP_EXCLUDE_FROM_POS_FILES:
            continue
        if fp.GetLayer() != pcbnew.F_Cu:
            raise SystemExit(ref + " is on the bottom; Economic assembly is top-side only")
        pads = [p.GetPosition() for p in fp.Pads()]
        x = (min(p.x for p in pads) + max(p.x for p in pads)) / 2
        y = (min(p.y for p in pads) + max(p.y for p in pads)) / 2
        rows.append((ref, pcbnew.ToMM(x), -pcbnew.ToMM(y), fp.GetOrientationDegrees() % 360))
    with open(os.path.join(OUT, "cpl.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
        for ref, x, y, rot in sorted(rows, key=lambda r: natural(r[0])):
            w.writerow([ref, f"{x:.4f}mm", f"{y:.4f}mm", "Top", f"{rot:.1f}"])


def natural(ref):
    i = len(ref.rstrip("0123456789"))
    return ref[:i], int(ref[i:] or 0)


def main():
    os.makedirs(OUT, exist_ok=True)
    gerbers()
    bom()
    cpl()
    print("wrote", OUT)


if __name__ == "__main__":
    main()

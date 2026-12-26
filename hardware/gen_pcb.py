#!/usr/bin/env python3
"""Generate siggen-adapter.kicad_pcb: outline, placement, nets, GND pours, silk.

Run with KiCad's bundled Python after exporting net.xml. Discards routing;
run route.py afterwards. Board mm, origin top-left, +y down.
"""
import os
import xml.etree.ElementTree as ET

import pcbnew
from pcbnew import FromMM as mm, VECTOR2I

HERE = os.path.dirname(os.path.abspath(__file__))
FPDIR = "/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints/"
OUT = os.path.join(HERE, "siggen-adapter.kicad_pcb")
W, H = 66.0, 68.0

PLACE = {  # ref: x, y, rotation
    "J1": (6.8, 34, 90), "J2": (30, 4.9, 180),
    "J3": (59.2, 15, 270), "J4": (59.2, 34, 270), "J5": (59.2, 53, 270),
    "F1": (37.5, 5, 0), "D2": (44.5, 5, 0), "R7": (45, 9.5, 180), "C1": (40.5, 9.5, 180),
    "C2": (35.5, 31, 0), "U1": (31, 34, 0),
    "R3": (24.5, 30, 180), "R4": (24.5, 33, 180), "C3": (24.5, 36, 180),
    "R1": (24.5, 40.5, 0), "R2": (31, 40.5, 0),
    "R5": (36, 34.5, 0), "C4": (43.5, 32.5, 0), "R6": (43.5, 38, 180),
    "R8": (24.5, 45, 0), "D1": (31, 48, 0), "Q1": (38, 45, 0),
}
HOLES = [(4, 4), (62, 4), (4, 64), (62, 64)]
TEXT = [  # text, x, y, size
    ("GEN IN", 9, 24, 1.2), ("5Vpp max", 9, 45, 1.0),
    ("+", 30, 10.8, 1.4), ("-", 25, 10.8, 1.4), ("3.3-15V", 27.5, 12.8, 1.0),
    ("DC", 56, 5.5, 1.2), ("AC", 57, 24.5, 1.2), ("OC", 57, 42.6, 1.2), ("NEEDS PULL-UP", 57, 44.5, 0.8),
    ("SIGGEN ADAPTER C", 33, 64, 1.2),
]
POWER = ["VIN", "VPROT", "VDD"]


def main():
    root = ET.parse(os.path.join(HERE, "net.xml")).getroot()
    pad_net = {(x.get("ref"), x.get("pin")): n.get("name").lstrip("/") for n in root.find("nets") for x in n}
    board = pcbnew.CreateEmptyBoard()
    ds = board.GetDesignSettings()
    ds.SetCopperLayerCount(2)
    ds.m_TrackMinWidth = mm(0.15)
    ds.m_CopperEdgeClearance = mm(0.3)
    ns = ds.m_NetSettings
    for nc, width in ((ns.GetDefaultNetclass(), 0.3), (pcbnew.NETCLASS("Power"), 0.5)):
        nc.SetTrackWidth(mm(width)); nc.SetClearance(mm(0.2))
        nc.SetViaDiameter(mm(0.7)); nc.SetViaDrill(mm(0.3))
        if width == 0.5:
            ns.SetNetclass("Power", nc)
    for n in POWER:
        ns.SetNetclassPatternAssignment(n, "Power")

    nets = {}
    for name in sorted(set(pad_net.values())):
        nets[name] = pcbnew.NETINFO_ITEM(board, name)
        board.Add(nets[name])

    for c in root.find("components"):
        ref = c.get("ref")
        lib, name = c.find("footprint").text.split(":")
        fp = pcbnew.FootprintLoad(FPDIR + lib + ".pretty", name)
        fp.SetFPID(pcbnew.LIB_ID(lib, name))
        fp.SetReference(ref); fp.SetValue(c.find("value").text)
        x, y, rot = PLACE[ref]
        fp.SetPosition(VECTOR2I(mm(x), mm(y))); fp.SetOrientationDegrees(rot)
        board.Add(fp)
        for pad in fp.Pads():
            if (ref, pad.GetNumber()) in pad_net:
                pad.SetNet(nets[pad_net[ref, pad.GetNumber()]])
        if ref in ("J1", "J3", "J4", "J5"):
            # Trim the 4 mm shell pads so the BNC can sit at the board edge
            for pad in fp.Pads():
                if pad.GetNumber() == "2":
                    pad.SetSize(VECTOR2I(mm(2.8), mm(2.8)))
        if ref.startswith("J"):
            fp.Reference().SetLayer(pcbnew.F_Fab)
        else:
            fp.Reference().SetTextSize(VECTOR2I(mm(0.8), mm(0.8)))
            fp.Reference().SetTextThickness(mm(0.12))
    for i, (x, y) in enumerate(HOLES, 1):
        fp = pcbnew.FootprintLoad(FPDIR + "MountingHole.pretty", "MountingHole_3.2mm_M3")
        fp.SetFPID(pcbnew.LIB_ID("MountingHole", "MountingHole_3.2mm_M3"))
        fp.SetReference(f"H{i}"); fp.Reference().SetVisible(False)
        fp.SetPosition(VECTOR2I(mm(x), mm(y)))
        board.Add(fp)

    pts = [(0, 0), (W, 0), (W, H), (0, H)]
    for i in range(4):
        s = pcbnew.PCB_SHAPE(board); s.SetShape(pcbnew.SHAPE_T_SEGMENT); s.SetLayer(pcbnew.Edge_Cuts)
        s.SetStart(VECTOR2I(*map(mm, pts[i]))); s.SetEnd(VECTOR2I(*map(mm, pts[(i + 1) % 4])))
        s.SetWidth(mm(0.1)); board.Add(s)
    for t, x, y, size in TEXT:
        o = pcbnew.PCB_TEXT(board); o.SetText(t); o.SetLayer(pcbnew.F_SilkS)
        o.SetPosition(VECTOR2I(mm(x), mm(y))); o.SetTextSize(VECTOR2I(mm(size), mm(size)))
        o.SetTextThickness(mm(0.15)); board.Add(o)
    for layer in (pcbnew.F_Cu, pcbnew.B_Cu):
        z = pcbnew.ZONE(board); z.SetLayer(layer); z.SetNet(nets["GND"])
        z.SetMinThickness(mm(0.25)); z.SetLocalClearance(mm(0.3))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
        z.SetThermalReliefGap(mm(0.3)); z.SetThermalReliefSpokeWidth(mm(0.5))
        z.Outline().NewOutline()
        for x, y in pts:
            z.Outline().Append(mm(x), mm(y))
        board.Add(z)
    pcbnew.SaveBoard(OUT, board)


main()

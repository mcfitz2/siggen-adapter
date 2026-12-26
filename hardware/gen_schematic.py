#!/usr/bin/env python3
"""Generate the siggen-adapter schematic (v2: op amp + open collector).

Every connection is a net label or power symbol on the pin end, so there are
no wires. Needs kiutils: python3 gen_schematic.py
"""

import copy
import os
import uuid as _uuid

from kiutils.items.common import Effects, Font, Justify, Position, Property
from kiutils.items.schitems import (
    LocalLabel,
    NoConnect,
    SchematicSymbol,
    SymbolProjectInstance,
    SymbolProjectPath,
)
from kiutils.schematic import Schematic
from kiutils.symbol import SymbolLib

KICAD = "/Applications/KiCad/KiCad.app/Contents/SharedSupport"
SYMDIR = os.path.join(KICAD, "symbols")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "siggen-adapter.kicad_sch")
PROJECT = "siggen-adapter"


def uid():
    return str(_uuid.uuid4())


# --------------------------------------------------------------------------
# Symbol library handling
# --------------------------------------------------------------------------
_libs = {}


def _lib(name):
    if name not in _libs:
        _libs[name] = {s.entryName: s for s in SymbolLib.from_file(os.path.join(SYMDIR, name + ".kicad_sym")).symbols}
    return _libs[name]


def get_symbol(libid):
    """Return a standalone copy of a library symbol, flattened, keyed 'Lib:Name'."""
    lib, name = libid.split(":")
    sym = copy.deepcopy(_lib(lib)[name])
    if sym.extends:
        parent = copy.deepcopy(_lib(lib)[sym.extends])
        for u in parent.units:
            u.entryName = name
        sym.units = parent.units
        sym.extends = None
        # child properties override parent's; keep parent-only ones
        have = {p.key for p in sym.properties}
        sym.properties += [p for p in parent.properties if p.key not in have]
        for attr in ("pinNames", "pinNamesOffset", "hidePinNames", "hidePinNumbers", "inBom", "onBoard"):
            if getattr(sym, attr, None) is None:
                setattr(sym, attr, getattr(parent, attr, None))
    sym.libraryNickname = lib
    sym.entryName = name
    return sym


# --------------------------------------------------------------------------
# Schematic building
# --------------------------------------------------------------------------
sch = Schematic.create_new()
sch.version = "20230121"
sch.generator = "gen_schematic.py"
sch.uuid = uid()
sch.paper.paperSize = "A4"
sch.libSymbols = []
_embedded = {}
_local = []
_pwr_n = [0]


def embed(libid, pin_renames=None, pin_types=None, local=None):
    """Embed a library symbol. With pin_renames or pin_types the edited copy is
    saved to the project library (siggen.kicad_sym) under the name `local`."""
    key = local or libid
    if key in _embedded:
        return _embedded[key]
    sym = get_symbol(libid)
    if local:
        sym.libraryNickname = "siggen"
        sym.entryName = local
        for u in sym.units:
            u.entryName = local
            for p in u.pins:
                if pin_types and p.number in pin_types:
                    p.electricalType = pin_types[p.number]
                if pin_renames and p.number in pin_renames:
                    p.number = pin_renames[p.number]
        _local.append(copy.deepcopy(sym))
    for _p in sym.properties:
        _p.showName = False
    sch.libSymbols.append(sym)
    _embedded[key] = sym
    return sym


def _effects(hide=False, size=1.27):
    return Effects(font=Font(height=size, width=size), hide=hide)


def _label(net, x, y, side):
    ang = {"L": 180, "R": 0, "T": 90, "B": 270}[side]
    just = Justify(horizontally="right") if side == "L" else None
    e = Effects(font=Font(height=1.27, width=1.27), justify=just) if just else _effects()
    sch.labels.append(LocalLabel(text=net, position=Position(X=x, Y=y, angle=ang), effects=e, uuid=uid()))


def _side(angle):
    # pin angle = direction from connection end toward the body
    return {0: "L", 180: "R", 90: "B", 270: "T"}[int(angle) % 360]


def _add_symbol(libid, ref, x, y, value, footprint, lcsc="", in_bom=True, on_board=True, dnp=False, **kw):
    sym = embed(libid, **kw)
    inst = SchematicSymbol()
    inst.libraryNickname = sym.libraryNickname
    inst.entryName = sym.entryName
    inst.position = Position(X=x, Y=y, angle=0)
    inst.unit = 1
    inst.inBom = in_bom
    inst.onBoard = on_board
    inst.dnp = dnp
    inst.fieldsAutoplaced = True
    inst.uuid = uid()
    inst.properties = [
        Property(key="Reference", value=ref, id=0, position=Position(X=round(x + 2.54, 3), Y=round(y - 2.54, 3), angle=0), effects=_effects(hide=not in_bom)),
        Property(key="Value", value=value, id=1, position=Position(X=round(x + 2.54, 3), Y=round(y + 2.54, 3), angle=0), effects=_effects(hide=not in_bom)),
        Property(key="Footprint", value=footprint, id=2, position=Position(X=x, Y=y, angle=0), effects=_effects(hide=True)),
        Property(key="Datasheet", value="", id=3, position=Position(X=x, Y=y, angle=0), effects=_effects(hide=True)),
    ]
    if lcsc:
        inst.properties.append(Property(key="LCSC", value=lcsc, id=4, position=Position(X=x, Y=y, angle=0), effects=_effects(hide=True)))
    pins = [p for u in sym.units for p in u.pins]
    inst.pins = {p.number: uid() for p in pins}
    inst.instances = [SymbolProjectInstance(
        name=PROJECT,
        paths=[SymbolProjectPath(sheetInstancePath="/" + sch.uuid, reference=ref, unit=1)])]
    sch.schematicSymbols.append(inst)
    return pins


def place(libid, ref, x, y, value, footprint, nets, lcsc="", dnp=False, pin_renames=None, pin_types=None, local=None):
    """Place a symbol. nets: {pin_number: net_name | (net_name, 'flag')}.
    Unlisted pins get no-connect flags."""
    pins = _add_symbol(libid, ref, x, y, value, footprint, lcsc=lcsc, dnp=dnp,
                       pin_renames=pin_renames, pin_types=pin_types, local=local)
    if pin_renames:
        nets = {pin_renames.get(k, k): v for k, v in nets.items()}
    seen = set()
    for p in pins:
        key = p.number
        if key in seen:
            continue
        seen.add(key)
        px, py = round(x + p.position.X, 3), round(y - p.position.Y, 3)
        side = _side(p.position.angle)
        spec = nets.get(key)
        if spec is None:
            sch.noConnects.append(NoConnect(position=Position(X=px, Y=py), uuid=uid()))
            continue
        flag = False
        if isinstance(spec, tuple):
            spec, flag = spec[0], True
        if spec == "GND":
            gnd(px, py)
        else:
            _label(spec, px, py, side)
        if flag:
            pwr_flag(px, py)


def _power_sym(libid, value, x, y):
    _pwr_n[0] += 1
    _add_symbol(libid, "#PWR%02d" % _pwr_n[0], x, y, value, "", in_bom=False, on_board=False)


def gnd(x, y):
    _power_sym("power:GND", "GND", x, y)


def pwr_flag(x, y):
    _pwr_n[0] += 1
    _add_symbol("power:PWR_FLAG", "#FLG%02d" % _pwr_n[0], x, y, "PWR_FLAG", "", in_bom=False, on_board=False)


R_FP = "Resistor_SMD:R_0805_2012Metric"
C_FP = "Capacitor_SMD:C_0805_2012Metric"
TB = "TerminalBlock:TerminalBlock_MaiXu_MX126-5.0-0%dP_1x0%d_P5.00mm"
R_LCSC = {"10": "C17415", "100": "C17408", "1k": "C17513", "10k": "C17414", "30k": "C17621", "68k": "C17801"}


def r(ref, x, y, val, a, b):
    place("Device:R", ref, x, y, val, R_FP, {"1": a, "2": b}, lcsc=R_LCSC[val])


def c(ref, x, y, val, a, b, lcsc):
    place("Device:C", ref, x, y, val, C_FP, {"1": a, "2": b}, lcsc=lcsc)


# Input
place("Connector:Conn_Coaxial", "J1", 38.1, 50.8, "GEN IN", "Connector_Coaxial:BNC_TEConnectivity_1478035_Horizontal",
      {"1": "GEN", "2": "GND"})

# Supply: 3.3-15 V. The PTC plus TVS covers overvoltage and reversed leads;
# R7 limits what the op amp sees while the PTC trips.
place("Connector_Generic:Conn_01x02", "J2", 38.1, 101.6, "VIN 3.3-15V", TB % (2, 2),
      {"1": "VIN", "2": ("GND", True)}, lcsc="C5188434")
place("Device:Polyfuse", "F1", 63.5, 101.6, "100mA", "Fuse:Fuse_1206_3216Metric",
      {"1": "VIN", "2": "VPROT"}, lcsc="C269108")
place("Device:D_Zener", "D2", 81.28, 101.6, "SMAJ15A", "Diode_SMD:D_SMA", {"1": "VPROT", "2": "GND"}, lcsc="C693535")
r("R7", 104.14, 101.6, "10", "VPROT", "VDD")
c("C1", 119.38, 101.6, "10uF 25V", ("VDD", True), "GND", "C15850")
c("C2", 134.62, 101.6, "100nF", "VDD", "GND", "C49678")

# Gain -3 around VDD/2: Vb = VDD * 10/78, times (1 + 3) = 0.513 VDD
r("R1", 63.5, 50.8, "10k", "GEN", "INN")
r("R3", 81.28, 38.1, "68k", "VDD", "VB")
r("R4", 81.28, 63.5, "10k", "VB", "GND")
c("C3", 96.52, 63.5, "100nF", "VB", "GND", "C49678")
place("Amplifier_Operational:MCP6001-OT", "U1", 121.92, 50.8, "TLV9101IDBVR", "Package_TO_SOT_SMD:SOT-23-5",
      {"1": "AMP", "2": "GND", "3": "VB", "4": "INN", "5": "VDD"}, lcsc="C4368903", local="TLV9101IDBV")
r("R2", 144.78, 38.1, "30k", "INN", "AMP")
r("R5", 157.48, 50.8, "100", "AMP", "OUT_DC")
place("Device:C_Polarized", "C4", 175.26, 50.8, "47uF 25V", "Capacitor_SMD:CP_Elec_6.3x5.4",
      {"1": "OUT_DC", "2": "OUT_AC"}, lcsc="C4747959")
r("R6", 193.04, 50.8, "10k", "OUT_AC", "GND")

# Open collector
r("R8", 63.5, 147.32, "1k", "GEN", "OCB")
place("Device:D", "D1", 83.82, 147.32, "1N4148W", "Diode_SMD:D_SOD-123", {"1": "OCB", "2": "GND"}, lcsc="C81598")
place("Transistor_BJT:MMBT3904", "Q1", 111.76, 147.32, "MMBT3904", "Package_TO_SOT_SMD:SOT-23",
      {"1": "OCB", "2": "GND", "3": "OC"}, lcsc="C20526")

# Outputs: one BNC per signal
for ref, y, value, net in (("J3", 50.8, "OUT DC", "OUT_DC"), ("J4", 99.06, "OUT AC", "OUT_AC"), ("J5", 147.32, "OUT OC", "OC")):
    place("Connector:Conn_Coaxial", ref, 226.06, y, value, "Connector_Coaxial:BNC_TEConnectivity_1478035_Horizontal",
          {"1": net, "2": "GND"})

sch.to_file(OUT)
lib = SymbolLib(version="20231120", generator="gen_schematic.py")
lib.symbols = _local
lib.to_file(os.path.join(os.path.dirname(OUT), "siggen.kicad_sym"))
print("wrote", OUT)

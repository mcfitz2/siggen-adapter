#!/usr/bin/env python3
"""Simulate the adapter with ngspice across supplies, waveforms and loads.

The op amp is a behavioural stand-in for TLV9101, not TI's model:
1.1 MHz GBW, 4.5 V/us slew, output clamped 30 mV inside the rails, 60 ohm out,
diodes from the inputs to the rails.
"""
import os, re, subprocess, tempfile

NET = """* siggen adapter
.model D1N4148 D(IS=2.52n RS=0.568 N=1.752 CJO=4p TT=20n BV=100)
.model DESD D(IS=1e-15 RS=20)
.model Q3904 NPN(IS=6.734f BF=300 VAF=74 IKF=66.8m ISE=6.7f NE=1.26 RB=10 RC=1 CJE=4.5p CJC=3.6p TF=301p TR=240n)
Vs vin 0 {vdd}
Rfuse vin vddp 3
R7 vddp vdd 10
C1 vdd 0 10u ic={vdd}
C2 vdd 0 100n ic={vdd}
Vg g0 0 {src}
Rg g0 gen 50
R1 gen inn 10k
R2 inn aout 30k
R3 vdd vb 68k
R4 vb 0 10k
C3 vb 0 100n ic={vb0}
De1 inn vdd DESD
De2 0 inn DESD
* op amp: gm stage with slew limit into Cc, clamped integrator
Bgm 0 x I = 4.5u*tanh(1.1e6*6.2832*1p*(v(vb)-v(inn))/4.5u)
Cc x 0 1p ic={mid}
Rx x 0 1e12
Bhi x 0 I = v(x)>v(vdd)-0.03 ? (v(x)-v(vdd)+0.03)*1m : 0
Blo x 0 I = v(x)<0.03 ? (v(x)-0.03)*1m : 0
Bo ao 0 V = v(x)
Ro ao aout 60
R5 aout odc 100
C4 odc oac 47u ic={mid}
R6 oac 0 10k
Rldc odc 0 {rldc}
Rlac oac 0 {rlac}
R8 gen b 1k
D1 0 b D1N4148
Q1 oc b 0 Q3904
Vpu pu 0 {vdd}
Rpu pu oc 1k
.option method=gear reltol=1e-3
.tran {step} {stop} {start} {step} uic
.meas tran dcmax MAX v(odc)
.meas tran dcmin MIN v(odc)
.meas tran acmax MAX v(oac)
.meas tran acmin MIN v(oac)
.meas tran ocmax MAX v(oc)
.meas tran ocmin MIN v(oc)
.meas tran innmin MIN v(inn)
.meas tran per TRIG v(odc) VAL={mid} RISE=1 TARG v(odc) VAL={mid} RISE=2
.meas tran tr TRIG v(odc) VAL={lo} RISE=1 TARG v(odc) VAL={hi} RISE=1
.four {f} v(odc)
.end
"""
def run(vdd, kind, vpp, f, rldc=1e6, rlac=1e6):
    T = 1/f
    src = f"SIN(0 {vpp/2} {f})" if kind == "sine" else f"PULSE({-vpp/2} {vpp/2} 0 50n 50n {T/2} {T})"
    n = NET.format(vdd=vdd, src=src, mid=vdd/2, vb0=vdd*10/78, lo=.1*vdd, hi=.9*vdd, rldc=rldc, rlac=rlac,
                   step=T/2000, start=6*T, stop=10*T, f=f)
    p = os.path.join(tempfile.mkdtemp(), "a.cir"); open(p, "w").write(n)
    o = subprocess.run(["ngspice", "-b", p], capture_output=True, text=True); t = o.stdout + o.stderr
    m = {k: float(v) for k, v in re.findall(r"^(\w+)\s*=\s*([-+\d.e]+)", t, re.M)}
    if "dcmax" not in m: raise SystemExit(t[-3000:])
    th = re.search(r"THD:\s*([\d.e+-]+)", t)
    return m, float(th[1]) if th else float("nan")

print("vdd kind    vpp     f  rload |  OUT-DC lo..hi  |  OUT-AC lo..hi  |  OC lo..hi   | f_out  rise_us THD%  inn_min")
for vdd, sv in ((3.3, 1.0), (5, 1.6), (12, 4.0), (15, 4.9)):
    for kind, vpp in (("square", 5.0), ("sine", sv)):
        for f, rl in ((44.4, 1e6), (266.7, 1e6), (266.7, 1e3), (10000, 1e6)):
            m, thd = run(vdd, kind, vpp, f, rl, 1e6)
            print(f"{vdd:4} {kind:6} {vpp:4} {f:7} {rl:6.0e} | {m['dcmin']:6.2f} {m['dcmax']:6.2f}  | {m['acmin']:6.2f} {m['acmax']:6.2f}  | {m['ocmin']:5.2f} {m['ocmax']:5.2f} | {1/m['per'] if 'per' in m else 0:7.1f} {m.get('tr',0)*1e6 if kind=='square' else 0:6.2f} {thd if kind=='sine' else 0:5.2f} {m['innmin']:6.2f}")

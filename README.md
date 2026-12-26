# siggen-adapter

Turns a +/-2.5 V handheld signal generator (OWON HDS200 series) into 3.3 V, 5 V
or 12 V signals for bench testing automotive gauges. Output swing follows the
supply voltage.

**Status:** Rev C, simulated and rule-checked, not built.

One BNC in, three BNC out:

| Output | Signal |
|---|---|
| DC | 0 V to supply. Sine, triangle or square. For logic-style inputs |
| AC | Same signal centered on ground. For magnetic (VR) sensor inputs |
| OC | Open collector, square only. For inputs with their own pull-up |

## Use

1. Supply 3.3-15 V from a current-limited bench supply or battery. The board is
   not protected against alternator load dump: engine off if using a car battery.
2. Set generator offset to 0 V.
3. Square: 5 Vpp. The amplifier clips it to the rails.
4. Sine: about 1.0 Vpp at 3.3 V, 1.6 Vpp at 5 V, 4.0 Vpp at 12 V. More clips.
5. Never connect two outputs together. Unplug the real sensor before driving the
   gauge.

DC and AC are inverted relative to the generator (gain -3), and so is OC.
The outputs are signal level, not power drivers. OC has no current limit: always
use a pull-up of 1k or so, never connect it straight to a supply.

## Speedometer frequencies

`Hz = pulses_per_mile * mph / 3600`. At 16,000 pulses/mile: 60 mph = 266.7 Hz.

## Build

`hardware/build.sh` regenerates the schematic, board, routing, checks and
`hardware/jlcpcb/` order files. It overwrites manual edits to the KiCad files.
`sim/run_sim.py` runs the ngspice checks with a behavioural op amp model.

Soldered by hand: J1, J3, J4 and J5 are TE 1478035-series right-angle BNCs, J2
is LCSC C5188434. Check the BNCs against a 1:1 print first.

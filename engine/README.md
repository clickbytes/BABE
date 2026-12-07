# The reference implementation

The same engine as the one that will run on the card, small enough to read in one
sitting. [D-0003](../decisions/D-0003.md) rule 3 makes it the authority for
parity: the GPU engine is faster and this one is right, and where they disagree,
this one is taken to be correct until the disagreement is explained.

It answers [T-0004](../tasks/T-0004.md): a plugin and a scenario run, and the
output names every version that produced it.

```sh
python -m engine engine/scenarios/two_body.json --ticks 628
python -m engine engine/scenarios/plummer.json --ticks 4 --ledger
python -m engine engine/scenarios/plummer.json --ticks 20 --snapshot run.json
python -m engine --resume run.json --ticks 20
python -m unittest tests.test_engine
python analysis/tree_accuracy.py
```

**Standard library only.** Not minimalism: `python build.py --test` runs every
suite under `tests/` and the continuous integration installs nothing, so anything
imported from outside would fail on four configurations. A toy run is hundreds of
parcals, so plain Python is enough. NumPy, Rust and CUDA arrive with their own
install step in the pipeline.

## The parts

| File | What it holds |
| --- | --- |
| [`state.py`](state.py) | version 2 of the state description: one array per field, hot fields apart from cold, positions as a cell and an offset, composition stored sparsely |
| [`ledger.py`](ledger.py) | the conserved quantities, every sum through `math.fsum` |
| [`engine.py`](engine.py) | the clock, the kick-drift-kick step, per-parcel step levels, and the drift report |
| [`contract.py`](contract.py) | what a plugin must declare, and the view that holds it to it |
| [`scenario.py`](scenario.py) | reading a scenario, and the guard that stops it changing a law |
| [`snapshot.py`](snapshot.py) | saving a run and resuming it exactly, including what a scenario never set |
| [`plugins/`](plugins) | one module per law. Three so far: two are the same law twice, and the third is a different regime |
| [`scenarios/`](scenarios) | initial conditions |

## Two laws, one physics

`gravity_newton` sums every pair and is exact. `gravity_tree` groups distant
parcels and is not, and its error is set by an opening angle.

Both are kept, and that is the point rather than an accident.
[D-0005](../decisions/D-0005.md) rule 1 says every speed-up must carry a
parameter and a reference limit; the exact plugin **is** the limit, and
[`analysis/tree_accuracy.py`](../analysis/tree_accuracy.py) checks that at an
opening angle of zero the tree reproduces it to 8 x 10^-16. Without that check
the angle would be a number with nothing behind it.

## A third law, a second regime

`pressure_sph` ([T-0008](../tasks/T-0008.md)) is gravity's gas-pressure counterpart,
not a variant of it: D-0002 keeps a scenario from changing a law, so a new
regime is a new plugin, never a parameter on an old one. It reads `support`,
state version 2's own per-parcel smoothing length, for the standard
symmetric SPH force, and the shared smoothing length a pair uses
(`0.5 * (support_i + support_j)`) is exactly what makes that force
antisymmetric, and so momentum-conserving, without a separate correction.

It is deliberately isothermal: one sound speed, no `internal_energy_rate`,
even though `engine.py` can now integrate that contribution into
`state.internal_energy` the way `_kick` integrates an acceleration into
momentum ([T-0009](../tasks/T-0009.md), closed). An isothermal gas is still a
real test problem in its own right (it is the usual first SPH validation
case), not a placeholder for one; what it cannot do is settle a collapse past
the point where the compressional work it does not track matters
([T-0010](../tasks/T-0010.md)).

`pressure_adiabatic` ([T-0011](../tasks/T-0011.md)) is that other regime: the
same symmetric SPH force, but pressure follows each parcel's own
`internal_energy` (an ideal-gas polytrope, `P = (gamma - 1) * rho * u`)
instead of one fixed sound speed, and it contributes `internal_energy_rate`
too -- the standard, energy-conserving SPH pair (Monaghan 1992): the
mechanical work the acceleration does and the heating the energy equation
gives are exact opposites by construction, not a correction bolted on
afterward. Checked by convergence (`tests/test_engine.py`'s
`TheAdiabaticPressureLaw`): `energy_total` drift shrinks by about 10x for a
10x smaller timestep, which is what a genuine closed exchange should do and a
formula error would not.

`cooling_relax` (T-0012) is a heat sink to pair with it: each parcel's specific
internal energy relaxes to a floor over a cooling time, a negative
`internal_energy_rate` with no acceleration. It is a **model law**, with no
sourced rate and no density dependence, so a result reached with it says what
happens when heat can leave at some rate, not what the early Universe does.
Checked against its analytic exponential decay under both integrators, by
convergence in the step, for the floor holding, and for momentum being
untouched (`TheRelaxationCooling`).

## What the engine guarantees, and how each one was seen to fail

A guarantee nobody has watched fail is not a guarantee. Each of these has a test
in [`tests/test_engine.py`](../tests/test_engine.py) that breaks it on purpose.

- **A plugin cannot read a field it did not declare.** It is handed a view, not
  the state, and the view raises with the field's name. So a manifest cannot
  drift out of date: one that understates its reads makes the plugin fail.
- **A plugin cannot write.** It returns a contribution and the engine applies it.
  So a plugin cannot touch the ledger, move a parcel behind the engine's back, or
  create mass.
- **A scenario cannot introduce a parameter**, only move one the plugin offers,
  and it cannot silently run on a version of a law other than the one installed.
- **An approximate plugin must name its parameter and the value at which it
  becomes exact**, and that the parameter is one it actually takes is checked.
- **Time is an integer count of ticks.** Physical time is derived from it and
  never accumulated, so two runs that should be at the same instant are.
- **A law that has no value says so.** Two parcels at the same point with no
  softening raise rather than return zero: a silent zero would hide a scenario
  that cannot be integrated.

## What it measured

Three results, from the runs above on 2026-12-06. The figures are in
[T-0004](../tasks/T-0004.md) and [C-0006](../claims/C-0006.md) with their date.

**The analytic orbit is reproduced, and the integrator's error is the predicted
one.** Two equal masses, G and the total mass and the separation all one: energy
−0.125 and angular momentum 0.25, both to fourteen places at the start and to
eight and ten after a full orbit. The radius wanders by 2.500 x 10^-5 against
(ωh)²/4 = 2.5 x 10^-5 predicted for kick-drift-kick, and the wandering does not
grow between the halves of the orbit. The test brackets that figure from both
sides, so it checks the order of the scheme and its coefficient rather than
passing a tolerance.

**Individual time steps cost about four orders of magnitude of conservation.**
The same two bodies with one of them advanced half as often drift by 8.6 x 10^-6
against 2.6 x 10^-10 when both advance every tick. The two scenarios are the same
physical system, so that difference is the price of
[D-0005](../decisions/D-0005.md) rule 8 and nothing else. The test requires the
price to be *present*: a run that showed none would mean the levels were being
ignored.

**The tree's error falls as the cube of the opening angle with the monopole
alone, and as the fourth power with the quadrupole.** The expansion is taken
about each node's centre of mass, which makes the dipole term vanish: the
monopole then leaves the quadrupole leading, and carrying the quadrupole leaves
the octupole. Measured, for each halving of the angle: 7.4 and 8.2 times less
error against 8 expected, and 12.3 and 15.3 against 16.

**A better multipole order is a poor way to buy speed, and the measurement says
so.** At a fixed error of 10^-3 the quadrupole tolerates an angle of 0.50 where
the monopole needs 0.35, which is worth only 1.15 times fewer interactions at 512
parcels. It was estimated at about three before measuring. The gain grows with
the cloud, to 1.67 at 4 096, because in a shallow tree most of the work is
already direct pairs inside leaves and no multipole order touches those. Above an
angle of about 1.5 the quadrupole stops helping altogether and is slightly worse,
because the expansion is not converging there.

## What it does not do

No nuclear, chemical, thermodynamic or radiative physics: six of the eight slots
of [D-0004](../decisions/D-0004.md) are empty. The composition is carried and
never changed, so baryon number, charge and lepton number stand at zero in the
ledger — recorded as zero and visible, because a part left out would be mistaken
for a part conserved.

The scenario format is JSON and not the TOML that
[D-0004](../decisions/D-0004.md) names. That is forced, not chosen: Python gained
a TOML reader in 3.11, the tests run on 3.10 as well, and nothing is installed.
The engine's own format stays open and [T-0004](../tasks/T-0004.md) records the
question.

# The simulator — draft specification, 2026-12-06

A draft. It collects what the decisions fix (D-0002, D-0003, D-0004) and proposes the rest. Nothing here is built. T-0004 is closed when a toy plugin and a toy scenario run in the reference implementation and the output names every version it used.

The earlier program, GENESIS, is described in [the legacy manifest](../simulations/legacy/genesis/README.md). This document says what is kept from it and what is replaced.

## The parts

| Part | Language | What it does | What it never does |
| --- | --- | --- | --- |
| Engine | Rust | holds the state, steps time, keeps the ledger, loads plugins and scenarios, writes output | contains a physical law |
| Plugin | CUDA, with a Python twin | one physical law for one regime | keeps the ledger, changes another plugin's state without declaring it |
| Scenario | a text file | initial conditions, parameters, seed, which plugins and which versions | changes a law |
| Interface | Rust, drawn with WGPU | shows the state, edits scenarios, starts, pauses and rewinds | changes the physics |
| Reference | Python, standard library | the same engine, small and readable; the authority for parity. Written: [`engine/`](../engine/README.md) | runs at high resolution |

One rule ties them: a result is a scenario plus the exact versions of the engine, of the state description and of every plugin. The same scenario under a new plugin version is a new result and never overwrites the old one.

## The state

One parcel is a population of matter, not a particle.

**Version 2, in force.** The fields are the same fields; what changed is how they are grouped and that mass is stored. [D-0005](../decisions/D-0005.md) rules 4 to 6 give the reason, and the reason is a measurement: a parcel of version 1 was 240 bytes, of which 176 was the array of 44 species, and a gravity kernel needs a position and a mass, which is 28 bytes. Grouping by how often a field is touched means a gravity step reads 52 bytes instead of 240.

| Group | Field | Bytes | Meaning |
| --- | --- | --- | --- |
| hot | id | 4 | permanent identifier, never reused |
| hot | cell | 12 | the index of the cell holding the parcel, as three 32-bit integers |
| hot | offset | 12 | the position inside that cell, as three 32-bit floats: this is what keeps precision local while the region may be any size |
| hot | momentum | 12 | three components |
| hot | **mass** | 4 | **new in version 2.** In version 1 it was implied by the species array, so finding it meant reading the 176 bytes the grouping exists to avoid |
| hot | support size | 4 | the size over which the parcel is spread; set by density, not fixed |
| hot | step level | 4 | which power of two of the tick this parcel steps at |
| warm | internal energy | 4 | heat |
| warm | radiation energy | 4 | light held by the parcel; one number, no direction and no spectrum yet |
| cold | composition | 6 to 176 | the amount of each species, matter and antimatter. Stored **sparsely**: a count and the species above a threshold, with the full array of 44 as a fallback |
| cold | provenance | 8 | where the matter came from; form to be decided with C-0004 |

Hot is 52 bytes, warm 8. A parcel carrying six species is **99 bytes** and one needing the full array is 244. Early matter is hydrogen, helium and electrons, so a parcel carries three entries and not 44.

Declared once for the whole state: the number of spatial dimensions (3), the unit of length, of mass and of time with their exact conversion to SI, and the list of species. The species list is not yet written, which is why baryon number, charge and lepton number stand at zero in the ledger of the reference implementation.

A change to this table is a new version of the state description, with a stated conversion from the old one. The legacy program already converts older checkpoints; that practice is kept. Version 1 is not revised: the 240-byte figure the spike measured belongs to it, and [T-0005](../tasks/T-0005.md) keeps it as measured.

## The eight slots

The domains D1 to D8 of [the research plan](RESEARCH_PLAN.md), as plugin slots. Seven are active at first.

| Slot | Covers | In the legacy source, as read | First target |
| --- | --- | --- | --- |
| D1, D2 | protons and neutrons in nuclei | species with real masses from tables | keep the masses, add measured reaction data |
| D3 | excited nuclear states | absent | later |
| D4 | reaction kinetics | invented rates as smooth switches in temperature | rates from published tables |
| D5 | electrons, atoms, molecules | recombination, ionisation, H2 and CO with invented rates | reference cases for recombination |
| D6 | heat, pressure, radiation | pressure from density and temperature, one cooling law | equation of state, cooling, shocks with momentum |
| D7 | gravity and other long-range forces | Newtonian, softened, acting at once | gravity first; the first plugin to build |
| D8 | elementary constituents, antiparticles | two quark species with an invented mass; antimatter set by hand | last |

An open point: D4 is a process and the others are kinds of state. The slots may need to be redrawn as "what is stored" and "what changes it". To settle in T-0004.

## Time

1. Time is in physical units. The legacy program has model units and no mapping to physical time.
2. Simulation time is an integer count of the smallest tick. It does not lose precision however long the run.
3. Each parcel has its own step, a power of two of the tick, set by the fastest thing happening to it: sound crossing it, gravity pulling it, a reaction changing it. All parcels meet at the same instants.

   **Every parcel drifts every tick; only the parcels taking a step have their force recomputed.** Measured on 2026-12-06 ([T-0004](../tasks/T-0004.md)): drifting only the parcels taking a step leaves a slow one a whole step ahead of the fast ones, which then feel a force from its future, and that costs a factor of about 104 in conservation. Drifting everybody costs three multiplications a parcel, and the force is the expensive part. The two schemes agree exactly when all levels are the same, which is the check that keeps the earlier figures good.

   **The saving from individual steps is smaller than it looks.** It is one over the sum of (fraction of parcels at level L) / 2^L, so it is governed by how many parcels remain at the **finest** level, not by the density contrast. With half the parcels at the finest level it cannot pass 2, at any contrast. Measured on a relaxed cloud: 1.39 times against a ceiling of 1.49. This pulls against putting resolution where structure forms, which creates parcels exactly where the steps are finest, and the trade has not been measured on a collapse.
4. A process faster than the step is integrated inside the step by its plugin.
5. Three clocks are kept apart: simulation time, display time, wall time.

A limit to state plainly: the time scales of quarks and of stars differ by more than thirty powers of ten. No run resolves both. Each plugin describes its regime averaged over what is faster than it.

## The ledger

The engine, not the plugins, sums at every step, in 64-bit precision:

- baryon number, electric charge, lepton number;
- momentum and angular momentum;
- energy, in parts: rest, heat, radiation, motion, gravity;
- the amount of each species, against what the reactions declare.

The drift of each is written to the output and shown in the interface. A run whose drift passes the tolerance of its scenario is marked, not hidden. The legacy ledger leaves out the energy of motion and of gravity; this one does not.

Two things about reading it, both settled by measurement on 2026-12-06:

- **The separate energy parts are reported and are not part of the conservation test.** Kinetic energy rising as potential falls is the system doing what it does, and a test that ranked the parts would report every collapsing cloud as a broken integrator. What is tested is the total, the momenta, the angular momenta and the counted quantities.
- **Reading the ledger costs a full force evaluation**, because the potential energy of the whole state needs every parcel and a step asks the plugins only about the parcels that are moving. The counters are charged for it, so a run that read its ledger every tick would see its saving from individual steps disappear into the measurement. That is the right way round: the cost of measuring belongs in the measurement.

## A plugin

Proposed manifest, one per plugin:

```toml
name = "gravity-newton"
slot = "D7"
version = "0.1.0"
state = 1                       # version of the state description it was written for
reads = ["cell", "offset", "mass"]
changes = ["momentum"]
valid = "speeds far below light; no expansion of space"
conserves = ["momentum", "energy"]
source = "gravity_newton.cu"    # the CUDA kernel
reference = "gravity_newton.py" # the Python twin
```

The engine compiles the kernel when it starts. This was measured on 2026-12-06 ([T-0005](../tasks/T-0005.md), [the spike](../engine/spike/README.md)): NVRTC compiles CUDA C++ in the process, with no host compiler, so a plugin stays a text file.

**It compiles to machine code for the card that is present, not to PTX.** On the development machine the driver supports CUDA 13.2 and the toolkit is 13.4, and the driver refuses the PTX that the newer NVRTC emits. A plugin therefore names the architectures it is built for, and the engine compiles for the card it finds. Shipping PTX alone would fail on a machine whose driver is behind its toolkit.

A parity test runs the kernel and the twin on the same small state and compares them within a tolerance written in the test.

## A scenario

Proposed form:

```toml
name = "cloud-many-centres"
question = "Q-0002"
seed = 12
state = 1
engine = "0.1.0"
plugins = { D6 = "gas-ideal 0.1.0", D7 = "gravity-newton 0.1.0" }

[units]
length = "parsec"
mass = "solar mass"
time = "year"

[initial]
shape = "uniform sphere"
radius = 100.0
mass = 1.0e6
temperature = 100.0
parcels = 1048576

[tolerance]
energy_drift = 1.0e-4
```

The values above show the form and are not a proposal for a run. In the legacy program the scenario is written into the code: the sphere, the share of antimatter and the rates sit in one place. Here they are separate, so that a number set by hand is visible as a number set by hand.

## The interface

Kept from the legacy program, which is a good start here:

- a time axis of stages, with the first time each was reached;
- layers of the view: matter, density, pressure, temperature, radiation, recycled matter;
- run until a named event;
- the history of one object, with what led to it;
- an audit of the ledger on demand;
- saving and loading of state, and export of one frame;
- a mode with no drawing, which gives the same result.

Added: a time axis in years, a scenario editor, rewind from states held in host memory, and the ledger as a graph over time.

## Memory and resolution

Measured on the development machine (D-0003): 8 GB of video memory, about 5.9 GB of it free while the display stays on the same card, 127.8 GB of host memory, 10 cores and 16 threads.

- The whole state lives in host memory. The GPU holds the part being worked on.
- Resolution goes where structure forms: parcels split where matter collapses and merge where it is thin.
- Distant gravity is grouped, near gravity is not. Each parcel against every other is not possible: a million parcels make a million million pairs a step, which the spike measured at about 31 s.
- The grouping carries an opening angle, and the exact law is kept beside it as the reference that angle is measured against ([D-0005](../decisions/D-0005.md) rule 1).
- The grouping also carries a multipole order: the monopole alone, or the quadrupole as well. The error falls as the cube of the angle with the monopole and as the fourth power with the quadrupole, because the expansion about a centre of mass makes the dipole vanish. Measured, at a fixed error, the quadrupole is worth 1.15 times fewer interactions at 512 parcels and 1.67 at 4 096 ([T-0004](../tasks/T-0004.md)). Above a wide enough angle it stops helping, so the angle is chosen from the error and never from the cost.
- Parcels are held in spatial order, by interleaving the bits of the cell index, so that neighbours in space are neighbours in memory.
- No single kernel launch runs much longer than a second while the display is on the same card, so the operating system's watchdog does not end a run.
- Reactions are computed on the GPU: each parcel is independent of its neighbours.

Measured on 2026-12-06 ([T-0005](../tasks/T-0005.md)), replacing the earlier estimates:

- **240 bytes a parcel** for version 1 of the state description, 480 with the working copy a step needs.
- **15 529 847 parcels** was the largest allocation the card took, at 6.94 GiB free. The figure moves with what the desktop is showing.
- **About 31 s for one step at 1 048 576 parcels** by direct summation, from a measured 3.5e10 pairs a second. This is why distant gravity needs a grid or a tree, and it is not a limit of the card.
- **A 64-bit state costs about 5.2 times** a 32-bit one on this card, while a 32-bit state moves the energy sum by only about 4e-9 relative. That is the measurement behind rule 5 of D-0003.

Host memory holds the whole state, so 15.5 million is what the card works on at once and not a limit on the simulation. The legacy program has 360 parcels.

**At version 2 of the state description**, a typical parcel is 99 bytes rather than 240. With one working copy of the hot fields, about **49 million** typical parcels fit in the 6.94 GiB measured free, and about **a billion** in 100 GB of host memory. Those are ceilings on storage and not predictions of speed; the speed comes from the grouping, and what that costs and buys is measured in [`analysis/tree_accuracy.py`](../analysis/tree_accuracy.py).

**What the grouping is worth, measured rather than assumed.** At an accepted error of 10^-3 in the force, an opening angle of 0.35 is usable. Extrapolating its interaction count on the two shapes, N squared and N log N, from a cloud of 512 parcels:

| Parcels | Direct, interactions | Grouped, interactions | Cheaper by |
| --- | --- | --- | --- |
| 8 192 | 6.7e7 | 5.1e6 | 13x |
| 131 072 | 1.7e10 | 1.1e8 | 161x |
| 1 048 576 | 1.1e12 | 1.0e9 | 1 097x |
| 16 777 216 | 2.8e14 | 1.9e10 | 14 620x |

At the rate the spike measured, one step at 1 048 576 parcels falls from about 31 s to about 0.03 s. That is an extrapolation from a measurement, not a target.

## What it does not contain

The list is kept in [the research plan](RESEARCH_PLAN.md#what-the-model-does-not-contain-yet). Each line there limits what a result may be said to show.

## Order of building

1. The reference in Python with one plugin, gravity, and the ledger.
2. The engine in Rust with the same plugin in CUDA, and the parity test.
3. The window: the view and the time axis.
4. Further plugins, one at a time, each with its twin and its reference test.

## To settle

1. The units stored inside the engine: SI, or units set by the scenario with an exact conversion.
2. Whether the eight slots are redrawn as state and process.
3. The form of provenance (C-0004).
4. The scenario file format. This record names TOML; the reference implementation reads JSON, because Python gained a TOML reader in 3.11 and the tests run on 3.10 with nothing installed. One format for both, or one each, is undecided.
5. The species list, which nothing has written yet. Until it exists, baryon number, charge and lepton number are zero in the ledger.
6. How a plugin declares the architectures it is built for, now that compiling to machine code for the card is required rather than optional.

Settled on 2026-12-06: a plugin can be compiled when the engine starts (T-0005), and the reference implementation uses the standard library alone, because `build.py --test` runs every suite under `tests/` and the continuous integration installs nothing. Items 1 to 5 of this specification's own list are settled too, by the reference implementation in [`engine/`](../engine/README.md): what a plugin receives and returns, how it declares its version and range of validity, what the engine ledgers, the fields of a scenario, and that every output names every version. Item 5, converting a state from one version of the description to the next, is **not** settled: version 2 exists and no converter from version 1 does, because no state was ever written under version 1.

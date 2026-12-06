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
| Reference | Python, standard library | the same engine, small and readable; the authority for parity | runs at high resolution |

One rule ties them: a result is a scenario plus the exact versions of the engine, of the state description and of every plugin. The same scenario under a new plugin version is a new result and never overwrites the old one.

## The state

One parcel is a population of matter, not a particle. Proposed fields, version 1 of the state description:

| Field | Meaning | Note |
| --- | --- | --- |
| id | permanent identifier | never reused |
| cell, offset | position: the index of a cell and a small offset inside it | keeps precision in a large space without 64-bit coordinates |
| momentum | three components | |
| species | the amount of each species, matter and antimatter | 44 in the legacy list |
| internal energy | heat | |
| radiation energy | light held by the parcel | one number; no direction and no spectrum yet |
| support size | the size over which the parcel is spread | set by density, not fixed |
| provenance | where the matter came from | form to be decided with C-0004 |
| step level | which power of two of the tick this parcel steps at | |

Declared once for the whole state: the number of spatial dimensions (3), the unit of length, of mass and of time with their exact conversion to SI, and the list of species.

A change to this table is a new version of the state description, with a stated conversion from the old one. The legacy program already converts older checkpoints; that practice is kept.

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
- Distant gravity is computed on a grid in host memory, near gravity on the GPU. Each parcel against every other is not possible: a million parcels make a million million pairs a step.
- Reactions are computed on the GPU: each parcel is independent of its neighbours.

Measured on 2026-12-06 ([T-0005](../tasks/T-0005.md)), replacing the earlier estimates:

- **240 bytes a parcel** for version 1 of the state description, 480 with the working copy a step needs.
- **15 529 847 parcels** was the largest allocation the card took, at 6.94 GiB free. The figure moves with what the desktop is showing.
- **About 31 s for one step at 1 048 576 parcels** by direct summation, from a measured 3.5e10 pairs a second. This is why distant gravity needs a grid or a tree, and it is not a limit of the card.
- **A 64-bit state costs about 5.2 times** a 32-bit one on this card, while a 32-bit state moves the energy sum by only about 4e-9 relative. That is the measurement behind rule 5 of D-0003.

Host memory holds the whole state, so 15.5 million is what the card works on at once and not a limit on the simulation. The legacy program has 360 parcels.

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
4. How a plugin declares the architectures it is built for, now that compiling to machine code for the card is required rather than optional.

Settled on 2026-12-06: a plugin can be compiled when the engine starts (T-0005), and the reference implementation uses the standard library alone, because `build.py --test` runs every suite under `tests/` and the continuous integration installs nothing.

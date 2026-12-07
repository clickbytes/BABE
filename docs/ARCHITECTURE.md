# Architecture

How BABE is put together, from the question it asks to the code that answers it. Written 2026-12-07 after [D-0007](../decisions/D-0007.md) fixed the ladder of simplifications. Where this file and a decision disagree, the decision wins; where it and [ENGINE.md](ENGINE.md) disagree about the engine's parts, ENGINE.md wins. A line marked *estimate* has not been measured; a line marked *measured* names where.

## 1. What it is for

The project asks whether local, conservation-constrained transformations of weighted matter populations can describe the evolution of matter from a state with no atoms to the first stars, and it tests the author's idea inside that description ([HYPOTHESIS.md](../HYPOTHESIS.md)). It builds a simulator for that, and it builds the means to say how far the simulator can be trusted.

Two things follow that shape everything below.

- **No single computation spans the scales.** From a quark to a gas cloud is about 35 powers of ten; one run on this machine spans about two. The design is a *ladder* of effective models, each valid in one regime, each taking its inputs from the one below.
- **A result is worth what its comparison is worth.** Each rung is set against a formula or a measurement from a source record, with both uncertainties stated. A rung with no such comparison is shown as not validated.

## 2. The layers

```
 research records        claims  questions  decisions  tasks  sources  iterations
        |                      (what is asserted, asked, decided; evidence named)
        v
 the ladder              rung 0 ... rung 8      (D-0007: one effective model each)
        |  versioned tables with a source and a checksum pass upward
        v
 the engine              state  ledger  time  plugin contract  scenario  output
        |
        +-- plugins      one physical law each, with a manifest and a Python twin
        |
        +-- backends     Python reference  |  Rust on the CPU  |  CUDA on the GPU
        v
 the validation matrix   one row per rung and quantity: source value, model value, gap
```

The research records are the product; the code is how the records get their evidence. A number reaches a record only through a script named in the claim's `evidence`, so a reader can rerun it ([analysis/README.md](../analysis/README.md)).

## 3. The ladder

| Rung | Regime | Model | Dim | Runs on | Needs from below | Sourced target | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | the expanding background | Friedmann equation, temperature against time | 0 | CPU | parameters from a source | measured background temperature | [T-0013](../tasks/T-0013.md), not started |
| 1 | nuclei | binding energy from the AME2020 table | 0 | CPU | the table | the table itself, against a formula | **done**: [C-0031](../claims/C-0031.md) |
| 2 | nucleosynthesis | small reaction network (n, p, D, T, 3He, 4He, 7Li, 7Be) | 0 | CPU | rung 0, rung 1, rates from a source | helium-4 and deuterium abundances | [T-0013](../tasks/T-0013.md), [T-0016](../tasks/T-0016.md), not started |
| 3 | atoms | levels and ionisation | 0 | CPU | rung 2's composition | hydrogen levels, helium ionisation energy | [T-0014](../tasks/T-0014.md), not started |
| 4 | recombination | ionisation fraction against time | 0 | CPU | rungs 0, 2, 3 | the redshift of recombination | [T-0014](../tasks/T-0014.md), not started |
| 5 | primordial chemistry and cooling | H2 and H- network, cooling function | 0 | CPU, batched on the GPU | rungs 2, 4 | published cooling functions | [T-0014](../tasks/T-0014.md), not started |
| 6 | gas with gravity | SPH with a tree, pressure, cooling | 3 | GPU | rung 5's cooling and composition | shock tube, point explosion, free fall | partly built; [T-0015](../tasks/T-0015.md) |
| 7 | first stars | rung 6 with rungs 3 to 5, zoom-in | 3 | GPU | rungs 2 to 6 | stellar-mass ranges from the literature | not started |
| 8 | a star's interior | structure and burning | 1 | CPU | rungs 1, 2 | Lane-Emden, mass-luminosity | not started |

What passes between rungs is a **table, never a function call**: a file with a version, its source record, the resolution it was computed at, and a checksum. A rung may therefore be rerun, replaced or checked alone. The same scenario under a new rung output is a new result and never overwrites the old one.

**The reference line comes before the author's variants** ([D-0007](../decisions/D-0007.md) rule 6). Rungs 0 to 8 describe the standard account first. A variant (many centres, a different expansion) is then a change at a named rung and differs from something that was computed. The engine has no dark matter yet, which the standard account has the first stars forming within; that gap is recorded in [T-0015](../tasks/T-0015.md).

**Assumptions by rung.** [C-0019](../claims/C-0019.md) (a local patch of flat, non-expanding space) holds for rungs 6 and 7 only. Rungs 0 to 5 live in an expanding background, which [C-0023](../claims/C-0023.md) already assumes. [C-0021](../claims/C-0021.md) says no single law spans the rungs, which is why there are rungs.

## 4. The engine

The engine is what holds the state, steps time, keeps the ledger and loads plugins and scenarios. It contains no physical law. Its specification is [ENGINE.md](ENGINE.md); this section lists what the rest of the architecture relies on.

**State.** A parcel is a population of matter, not a particle ([C-0022](../claims/C-0022.md)). Fields are grouped by how often they are touched: *hot* (id, cell, offset, momentum, mass, support size, step level: 52 bytes), *warm* (internal energy, radiation energy: 8 bytes), *cold* (composition, stored sparsely, and provenance). Positions are a cell and an offset inside it, so precision stays local however large the region is. The grouping is a measurement: a gravity kernel needs 28 bytes and the first layout made it read 240 ([D-0005](../decisions/D-0005.md) rules 4 to 6).

**Plugins.** A plugin is one law for one regime. It declares a version, what it reads, what it changes and its range of validity. It returns a `Contribution` with acceleration, potential energy, internal-energy rate, work and a visit count, all required. The plugins written and in the reference implementation: `gravity_newton`, `gravity_tree`, `pressure_sph`, `pressure_adiabatic`, `cooling_relax`. A plugin never keeps the ledger and never changes another plugin's state without declaring it.

**Time.** Physical units; simulation time is an integer count of the smallest tick; each parcel has its own step, a power of two of the tick; every parcel drifts every tick and only the parcels taking a step have their force recomputed ([ENGINE.md](ENGINE.md#time)). A process faster than the step is integrated inside it by its plugin. Zero-dimensional rungs (networks) use an implicit stiff solver per parcel inside the step.

**Ledger.** The engine, not a plugin, sums every conserved quantity at every step in 64-bit precision: baryon number, charge, lepton number, momentum, angular momentum, energy in parts, and the amount of each species against what the reactions declare. Energy parts are reported and not tested; the total, the momenta and the counted quantities are tested. Reading the ledger costs a full force evaluation and is charged to the counters. Baryon number, charge and lepton number stand at zero today because the species list is not written ([T-0014](../tasks/T-0014.md) and rung 2 need it).

**Scenario.** A text file: initial conditions, parameters, a seed, which plugins at which versions, a tolerance and, new with D-0007, a **memory budget**. A scenario cannot change a law ([D-0002](../decisions/D-0002.md)). Every output names the versions of the engine, of the state description and of every plugin.

## 5. Resolution and the error budget

Resolution is not one number. Each rung has its own parameter, named in its iteration, and one rule judges them all ([D-0007](../decisions/D-0007.md) rule 3).

| Rung kind | Resolution parameter | What converges |
| --- | --- | --- |
| a network (rungs 2, 4, 5) | solver tolerance, number of species, time grid | final abundances |
| gas with gravity (rungs 6, 7) | parcels per Jeans mass; softening below the smallest resolved Jeans length; opening angle; Courant step | centre counts, core mass, radii |
| a star (rung 8) | number of shells, tolerance | structure variables |

**The rule.**

1. Run at least three resolutions.
2. Estimate the numerical error of each reported quantity from the differences between them (Richardson extrapolation where the order is known; the difference between the finest two where it is not, labelled so).
3. A quantity is resolved enough when its numerical error is below a third of the measurement uncertainty it is compared with.
4. A result carries two uncertainties: **numerical** (step 2) and **input** (the sources' uncertainties propagated through the model by repeated runs with the inputs drawn from their stated distributions, with an explicit seed).
5. The comparison is reported in units of both.

Where an uncertainty is far smaller than the model's error, as for nuclear binding energies (a table uncertainty of 0.025 MeV against a residual of 3.3 MeV, [C-0031](../claims/C-0031.md)), the gap in standard deviations is meaningless and the useful comparison is against the accuracy the next rung needs. The record says so rather than quoting the large number.

**Cost is reported at a fixed error**, never as parcels a second ([D-0005](../decisions/D-0005.md) rule 2), with two counters: interactions and nodes examined. Past results: the tree's cost at a fixed error grows as N^1.6 on the test cloud, not as N log N ([C-0006](../claims/C-0006.md)).

## 6. The validation matrix

A generated table, one row per rung and quantity. It is the project's account of how far to trust the simulator, and it is not typed.

| Column | Meaning |
| --- | --- |
| rung, quantity | e.g. 1, total binding energy |
| source | the source record the reference value comes from, with its reading level |
| reference value ± uncertainty | from the source, with units |
| model value | with the resolution it was computed at |
| numerical error, input error | the two terms of section 5 |
| gap | in standard deviations of both, or against the accuracy the next rung needs, labelled which |
| status | `validated`, `disagrees`, `not validated` (no sourced value) |
| evidence | the claim and script that produced it |

A script writes it from the analyses and a test regenerates it, as the analysis guide requires of every table. The first row is the nuclear binding energy of [C-0031](../claims/C-0031.md). A row for which no sourced value exists is shown as not validated, never omitted.

## 7. Backends, precision and memory

| Backend | Role | Status |
| --- | --- | --- |
| Python, standard library | the reference and the authority for parity; small, readable; runs the tests on four configurations | written: [`engine/`](../engine/README.md) |
| Rust on the CPU | threads, SIMD, the tree; the state in host memory | not started; measured in the spike ([T-0005](../tasks/T-0005.md)) |
| CUDA | the gas rungs; kernels compiled at start for the card present | spike done; not integrated |

**Rule for every faster backend.** It reproduces the Python reference within a tolerance written in a test, at a stated parameter ([D-0005](../decisions/D-0005.md) rule 1). A faster result that the reference cannot reproduce is not a result.

**Precision.** The GPU computes in 32 bits: a 64-bit state costs about 5.2 times as much on this card (*measured*, T-0005) and a 32-bit state moves the energy sum by about 4e-9 relative. The ledger sums in 64 bits on the CPU. Options for bitwise reproducibility (positions and momentum in fixed point, a per-step state hash that the Python, Rust and CUDA runs compare) are open design choices, not decided; assembly stays excluded by [D-0004](../decisions/D-0004.md) rule 7 until a measurement shows intrinsics fall short.

**The machine** (*measured* 2026-12-07): Intel i5-12600K with 10 cores and 16 threads, RTX 3070 Ti with 8 GB of which about 6.6 GB is free while the desktop is on, Rust 1.99, CUDA 13.4. Host memory was reported as 127.8 GB in the earlier measurement.

**Memory budget: 5 GB of device memory, a scenario field the engine enforces.** Accounting per parcel, *estimate* until [T-0015](../tasks/T-0015.md) measures it:

| Item | Bytes per parcel |
| --- | --- |
| hot and warm state | 60 |
| cold: composition for about 10 species | 40 |
| a working copy of the hot fields | 52 |
| tree nodes | 100 to 150 |
| neighbour data | recomputed, not stored |

That is 250 to 300 bytes, so 5 GB holds about 1.7 x 10^7 parcels at the top of the range, and the working figure is **about 5 x 10^6**. Direct summation at that size is out of reach: 3.5 x 10^10 pairs a second (*measured*) gives about 31 s a step at 10^6 parcels, which is why the tree is the algorithm and the arithmetic is secondary ([D-0005](../decisions/D-0005.md) rule 3).

## 8. Reproducibility and provenance

- Every random computation has an explicit seed written in the script and the iteration's method.
- Every input that is not committed has a line in [`data/inputs.tsv`](../data/inputs.tsv) with its source, access date, size and SHA-256, and the analysis refuses a file whose checksum differs ([S-0021](../sources/S-0021.md) is the first such input).
- Every output names the version of every part that produced it. A result is a scenario plus those versions.
- A prediction is committed on its own before the computation it predicts. A prediction written after reading a source says so. A missed prediction is recorded as missed.
- Generated files (`README.md`, `TODO.md`, `VERSIONS.md`, `build/`) are never edited by hand; `python build.py --check` runs before every commit.

## 9. Where things live

| What | Where |
| --- | --- |
| Records: claims, questions, decisions, tasks, sources, iterations | `claims/`, `questions/`, `decisions/`, `tasks/`, `sources/`, `iterations/` |
| The reference engine and its plugins | `engine/`, `engine/plugins/`, `engine/scenarios/` |
| The GPU spike | `engine/spike/` |
| Calculations behind a claim | `analysis/`, each with a row in [analysis/README.md](../analysis/README.md) |
| Tests | `tests/`; `python build.py --test` runs them all |
| Inputs | `data/` (committed), `external/` (fetched, ignored by git) |
| Specifications | `docs/` ([ENGINE.md](ENGINE.md), [RESEARCH_PLAN.md](RESEARCH_PLAN.md), [FRAMEWORK.md](FRAMEWORK.md), this file) |
| The legacy program, not run | `simulations/legacy/genesis/` |

## 10. What exists and what does not

| Part | State |
| --- | --- |
| Python reference engine, five plugins, ledger, two-level time stepping | built and tested |
| Gravity tree with a measured accuracy and cost | built ([C-0006](../claims/C-0006.md)) |
| Rung 1, binding energies against the table | done ([C-0031](../claims/C-0031.md)) |
| Rungs 0, 2 to 5, 7, 8 | not started; tasks T-0013, T-0014 |
| Rung 6 verification problems (Sod, Sedov) | not started ([T-0015](../tasks/T-0015.md)) |
| Species list and the ledger terms that need it | not written |
| Dark matter | absent from the engine |
| Rust engine, CUDA integration, the window, the validation-matrix script | not started |
| Physical cooling and chemistry rates | none sourced; `cooling_relax` is a model law |

## 11. Open decisions

1. The architecture of the Rust engine and its interface to the plugins (the author's, [T-0005](../tasks/T-0005.md)).
2. Whether the state carries a fixed-point position and momentum and a per-step hash for bitwise reproducibility.
3. Whether any kernel is ever written in assembly (needs a measurement first).
4. The species list, and the form of provenance ([C-0004](../claims/C-0004.md)).
5. The form of the table passed between rungs: a plain file with a header, or a typed container.
6. Which quantity the first gas-and-gravity rung is validated against in the standard reference line, given that dark matter is absent.
7. The scenario file format (TOML in the plan, JSON in the reference).

None of these blocks the next rung. Rung 2 is a zero-dimensional program and needs only sources and a species list.

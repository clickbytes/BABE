# BABE research plan — proposed, 2026-12-06

This is a plan, not evidence, an adopted theory or a release. The research framework is imported from [clickbytes/research-boilerplate at 46b32b1e66b7038e2e21b73ff17499fa5d5053d6](https://github.com/clickbytes/research-boilerplate/tree/46b32b1e66b7038e2e21b73ff17499fa5d5053d6). Follow AGENTS.md; permanent record IDs are allocated with research.py. One iteration takes one question to a decision, with prediction fixed before result. The author decides the formulation and approves releases. The project is documented in English. BABE is the research programme; GENESIS is its experimental simulator; NCE is the nuclear-chemical component. The proposed expansion of BABE is Beyond Atoms, Before Everything.

## Direction, set 2026-12-06

The project has two layers, and they are kept apart.

1. **The instrument.** One engine, physics as versioned plugins, scenarios that cannot change a law (D-0002). The GPU is the main backend and counts only after parity with a reference implementation (D-0003). The statement in HYPOTHESIS.md is about this layer.
2. **The idea it is built to test.** The author's multi-centre idea: a very large primordial field, many first stars formed independently, galaxies seeded by them. It is not part of the formulation. It is a family of scenarios, and which variant is kept is the author's choice (T-0003).

The instrument comes first. The idea is then examined in the order in which its parts can be tested:

| Question | What it settles |
| --- | --- |
| Q-0002 | whether a cloud forms many centres at all |
| Q-0003 | whether a supernova can trigger a collapse |
| Q-0004 | whether the remnant of a first star can grow into the seed of a galaxy |
| Q-0005 | whether any observation tells the idea from the standard account |
| Q-0006 | whether similarity between levels is more than chance |
| Q-0007 | which variants of the family can state a prediction at all |

The claims these questions test are C-0007 to C-0010. The claims of the instrument itself are C-0001 to C-0006. Each question can end against the idea, and that is a result. What the simulator cannot do stays stated: it models a local cloud, not an expanding space, so statements about the whole Universe are outside it.

## Research question and scope

Can a common multiscale representation of matter, with local transitions constrained by applicable conservation laws, generate and track structures across physical regimes while retaining relevant observables as resolution changes? The primary objective is computational and falsifiable, not to prove a new origin of the Universe. The reference model precedes speculative cosmogenesis. Do not mistake a local Newtonian cloud for an expanding relativistic spacetime.

## Candidate state representation (8D + F)

D1 proton composition; D2 neutron composition; D3 nuclear quantum/excitation state; D4 reaction kinetics; D5 electronic and chemical state; D6 thermodynamic state; D7 external interactions; D8 elementary constituents and antiparticle sectors. F denotes measured hierarchical organization or fractal scaling, not an imposed fractal. These are descriptive domains, not eight independent spatial coordinates. Each is one plugin slot; seven are active at first and D8 is added last (D-0004). Space has three dimensions and time one. The number of spatial dimensions is a declared field of the state description, so that another number can be tried later as a scenario without rewriting the engine. Regime-specific state variables, fields, position, momentum and time must be formally specified. Binding energy and rates are generally derived, not arbitrary independent variables.

Represent a computational parcel by position, momentum, volume/support scale, weighted species populations, internal energy, radiation and provenance. Distinguish rest-mass changes from conserved quantum numbers and full energy accounting. Charge, baryon number and other invariants must be specified per reaction and physical approximation. Refine or coarsen using conservative operators; do not identify a superparticle with an individual quark or star.

## Candidate hypotheses, recorded as claims

- H1 (C-0001): a shared interface with regime-specific effective laws can represent elementary-to-gravitational evolution. Reject or restrict if necessary state information cannot be preserved.
- H2 (C-0002): selected dimensionless observables converge under population and spatial refinement at fixed physical parameters and boundary conditions. Reject within the stated domain if preregistered tolerances repeatedly fail.
- H3 (C-0003): hierarchical aggregation can lower computational cost at fixed error. Compare measured wall time, memory and error with a baseline.
- H4 (C-0004): local dynamics can produce successive structures and stellar recycling without a global stage scheduler. Reject a result if it depends on an arbitrary event time or unphysical numerical constraint.
- H5 (C-0005): aggregated provenance can conserve specified ancestry fractions through splitting, mixing, merging and reactions. Test against a tagged reference population.
- H6 (C-0006): some regimes exhibit reproducible finite-range scaling. Compare correlation dimension and related observables to null distributions and known synthetic structures; do not claim global fractality.
- H7 (a rule of method, applied to C-0008 and C-0010): a precisely specified alternative initial condition could yield discriminating predictions versus a standard reference. Lack of a differentiating observable leaves the hypothesis untestable rather than confirmed. The author's multi-centre idea is the first case (T-0003); Q-0005 looks for its observable.

The author's multi-centre idea is recorded as C-0007 to C-0010. Every claim is a conjecture with status `open`, and none has evidence.

## Experimental architecture

Physical specification and units are the source of truth. The simulator is one engine with physics plugins, one per regime, each with a version and a range of validity. A scenario pins the versions it uses and cannot change a law, and the engine, not the plugin, keeps the conservation ledger (D-0002; the specification is owed in T-0004). A readable reference implementation in Python is the authority. The GPU backend is the main way to run at high resolution and counts only after parity with the reference; the whole state lives in host memory and the GPU holds what it is working on (D-0003; the measurements are owed in T-0005). The engine is written in Rust with CUDA kernels, for NVIDIA cards only for now, and its interface is a native window in the same program; time is in physical units, kept as an integer count of ticks, with a step per parcel (D-0004). The draft specification is [ENGINE.md](ENGINE.md). Existing GENESIS RenderFrame v1 is a candidate visualization contract, not the full physical state. Separate mass, spatial, time, field and display resolution; rendering must never change physical evolution. Preserve checkpoints, deterministic random seeds where feasible, provenance and versioned binary schemas. Compare numerical convergence statistically when trajectories are chaotic.

## What the model does not contain yet

From the design and from a reading of the legacy source on 2026-12-06. Each line is a limit on what a result may be said to show.

- **Light with a direction and a colour.** Radiation is one number per parcel: no direction, no spectrum.
- **Magnetic fields.** None.
- **Expanding or curved space.** Space is flat and fixed, and gravity acts at once at any distance.
- **Dark matter.** None.
- **Black holes that grow.** A remnant is a label on a point mass.
- **The motion of neutrinos.** They are counted and do not travel.
- **Quantum behaviour.** Only its averaged effects, through the effective laws.

## Research roadmap (20 equally counted work packages)

| ID | Package | Proposed exit criterion |
| --- | --- | --- |
| R01 | Research foundation | Author-approved falsifiable formulation, assumptions and decision recorded |
| R02 | Historical evidence audit | Legacy artifacts pinned, reproduction attempted, discrepancies documented |
| R03 | Literature and existing models | Sources read with reading levels, novelty and competing approaches assessed |
| R04 | Formal state space | Regime-specific definitions and transition contracts, consistency tests |
| R05 | Physical units | Dimensional mapping and declared effective-law validity ranges |
| R06 | Elementary matter | Effective hadronization benchmark and explicit limits; no claim of full QCD |
| R07 | Nuclear evolution | Reaction table, Q-values, reverse channels and reference abundance tests |
| R08 | Atomic and molecular evolution | Recombination, ionization and chemistry checked against reference cases |
| R09 | Conservation laws | Species, charge, momentum and applicable energy ledgers tested; drift reported |
| R10 | Thermodynamics and radiation | Equation of state, cooling, transport and shock reference tests |
| R11 | Gravitational organization | Orbit, virial, collapse, fragmentation and angular momentum benchmarks |
| R12 | Stellar evolution | Calibrated effective stellar states and fuel consumption versus reference |
| R13 | Recursive matter evolution | Traceable natural recycling experiment, negative outcomes retained |
| R14 | Resolution convergence | Preregistered multi-seed, multi-resolution observable error comparisons |
| R15 | Hierarchical and fractal analysis | Known-dimension tests, finite scaling ranges and null comparisons |
| R16 | Portable compute architecture | Reference/backend parity, memory and performance benchmarks |
| R17 | Scientific visualization | Mass-weighted fields, independent clocks and verified state-only rendering |
| R18 | Alternative initial conditions | Explicit hypotheses, reference controls and discriminating predictions or identified untestability |
| R19 | External validation and red team | Independent audit of results, counterexamples and limitations |
| R20 | Research synthesis | Reproducible manuscript, source/data manifests, open questions and author-reviewed release |

Progress is closed work packages / 20, not the number of files or positive results. Current research progress: no package has met its exit criterion. Historical GENESIS prototype coverage is a separate metric and does not count as validation. A negative decision can close a package if its predefined exit criterion is met.

## Proposed iteration queue

0.1.0: falsifiable formulation (Q-0001), with the author's choice of variant (T-0003). Then, in the proposed order: historical reproducibility (T-0002); the engine, the plugin contract and the conservation ledger in the reference implementation (T-0004); GPU parity and measured limits (T-0005); the number of collapse centres, which includes the diagnosis of the central concentration (Q-0002); resolution convergence; supernova trigger or suppression (Q-0003); similarity between levels (Q-0006); nuclear references; consolidation and decision. The reading questions need no simulator and can run beside this on `research/*` branches: seed growth (Q-0004), the discriminating observable (Q-0005) and the sources they need (T-0006). The queue is provisional: each closed iteration recommends one next question. Do not create version branches out of order. About every third iteration consolidate. Predictions and acceptance criteria must be committed before experiments, with units, inputs, checksums and seeds.

## Reference experiments to design

Use independently sourced data for particle properties and isotope masses; compare primordial abundances to a standard BBN calculation (candidate PRIMAT), stellar behavior to an established stellar-evolution calculation (candidate MESA), and hydrodynamics/gravity to reference problems or established codes (candidate GADGET-4). These names are a reading queue, not yet read source records. Include analytic two-body orbits, controlled shock tubes, conservative split/merge, thermal equilibrium, and synthetic fractal null models. Fix tolerance, domain, seeds and comparison before runs. Separate absence of evidence from measured negative results.

## Resolution matrix

Initial benchmark levels: 360 (legacy), 4096, 16384, 65536 parcels; larger native targets 262144, 1048576 and beyond only after measured resource limits. Fix physical mass and initial continuous distribution, vary mass/spatial resolution and timestep independently, and compare statistics across multiple seeds. No promise of 100x acceleration. The development machine (D-0003) has 8 GB of video memory, about 5.9 GB of it free while the display stays on the same card, and 127.8 GB of host memory. An unmeasured estimate puts the limit near 8 million parcels on the GPU; T-0005 replaces it with measurements. Document effective closure validity and numerical error separately.

## Speculative work kept separate

Primordial Reservoir, Intergalactic Pond, Multicentric Cosmogenesis, matter–antimatter domains, alternative information propagation and emergent state spaces are open ideas, not conclusions.

The author's primordial-field family belongs here, and is now recorded claim by claim rather than described. Its shared premise, only subatomic matter at first (C-0011), is the standard sequence and separates the family from nothing. The variants the simulator can reach are C-0007, C-0008, C-0009 and C-0013. The variants about the whole Universe are outside the formulation until Q-0007 says whether each can state a prediction: a field with no beginning (C-0012), the Big Bang as a local event (C-0014), expansion as local motion (C-0015), a redshift with another cause (C-0016), and the observed Universe as one region among many (C-0010). Which are carried is the author's choice (T-0007). The last two are the most exposed to measurement, and that is their value: they can be ended quickly. Do not assume cold isolated free quarks or faster-than-light signaling as standard physics. Require independently specified dynamics, causal structure and observational discriminants before promoting any variant.

## Materials atlas track

The [materials plan](MATERIALS_PLAN.md) uses the atlas to compare composition, structure and conditions, starting with a proposed magnetic stacking benchmark. Its retrospective references, reserved predictions and feasibility checks use the same record workflow as the wider project.

## Agent workflow

Read AGENTS.md and build/BRIEF.md first; run research.py work; open one version branch; reserve IDs before parallel work; separate literature, formal modeling, numerical implementation and independent review. Append evidence, never rewrite a claim to match the result. A failed experiment is a result, not a reason to tune toward the expected picture. Run the official build checks before commits and releases. Keep author approval for formulation changes and merging a version. Record every outstanding task before opening a new research thread.

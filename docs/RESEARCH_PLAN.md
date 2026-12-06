# BABE research plan — proposed, 2026-12-06

This is a plan, not evidence, an adopted theory or a release. The research framework is imported from [clickbytes/research-boilerplate at 46b32b1e66b7038e2e21b73ff17499fa5d5053d6](https://github.com/clickbytes/research-boilerplate/tree/46b32b1e66b7038e2e21b73ff17499fa5d5053d6). Follow AGENTS.md; permanent record IDs are allocated with research.py. One iteration takes one question to a decision, with prediction fixed before result. The author decides the formulation and approves releases. The project is documented in English. BABE is the research programme; GENESIS is its experimental simulator; NCE is the nuclear-chemical component. The proposed expansion of BABE is Beyond Atoms, Before Everything.

## Research question and scope

Can a common multiscale representation of matter, with local transitions constrained by applicable conservation laws, generate and track structures across physical regimes while retaining relevant observables as resolution changes? The primary objective is computational and falsifiable, not to prove a new origin of the Universe. The reference model precedes speculative cosmogenesis. Do not mistake a local Newtonian cloud for an expanding relativistic spacetime.

## Candidate state representation (8D + F)

D1 proton composition; D2 neutron composition; D3 nuclear quantum/excitation state; D4 reaction kinetics; D5 electronic and chemical state; D6 thermodynamic state; D7 external interactions; D8 elementary constituents and antiparticle sectors. F denotes measured hierarchical organization or fractal scaling, not an imposed fractal. These are descriptive domains, not eight independent spatial coordinates. Regime-specific state variables, fields, position, momentum and time must be formally specified. Binding energy and rates are generally derived, not arbitrary independent variables.

Represent a computational parcel by position, momentum, volume/support scale, weighted species populations, internal energy, radiation and provenance. Distinguish rest-mass changes from conserved quantum numbers and full energy accounting. Charge, baryon number and other invariants must be specified per reaction and physical approximation. Refine or coarsen using conservative operators; do not identify a superparticle with an individual quark or star.

## Candidate hypotheses (not yet formal claims)

- H1: a shared interface with regime-specific effective laws can represent elementary-to-gravitational evolution. Reject or restrict if necessary state information cannot be preserved.
- H2: selected dimensionless observables converge under population and spatial refinement at fixed physical parameters and boundary conditions. Reject within the stated domain if preregistered tolerances repeatedly fail.
- H3: hierarchical aggregation can lower computational cost at fixed error. Compare measured wall time, memory and error with a baseline.
- H4: local dynamics can produce successive structures and stellar recycling without a global stage scheduler. Reject a result if it depends on an arbitrary event time or unphysical numerical constraint.
- H5: aggregated provenance can conserve specified ancestry fractions through splitting, mixing, merging and reactions. Test against a tagged reference population.
- H6: some regimes exhibit reproducible finite-range scaling. Compare correlation dimension and related observables to null distributions and known synthetic structures; do not claim global fractality.
- H7: a precisely specified alternative initial condition could yield discriminating predictions versus a standard reference. Lack of a differentiating observable leaves the hypothesis untestable rather than confirmed.

## Experimental architecture

Physical specification and units are the source of truth. Use a readable reference implementation (proposed Python), JavaScript for an interactive laboratory, then native C++/Rust or GPU backends only after parity tests. Existing GENESIS RenderFrame v1 is a candidate visualization contract, not the full physical state. Separate mass, spatial, time, field and display resolution; rendering must never change physical evolution. Preserve checkpoints, deterministic random seeds where feasible, provenance and versioned binary schemas. Compare numerical convergence statistically when trajectories are chaotic.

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

0.1.0: falsifiable formulation (Q-0001). Then historical reproducibility; literature audit and consolidation; formal state definition; conservation; central collapse diagnosis; resolution convergence; nuclear references; independent collapse centers; consolidation and decision. The queue is provisional: each closed iteration recommends one next question. Do not create version branches out of order. About every third iteration consolidate. Predictions and acceptance criteria must be committed before experiments, with units, inputs, checksums and seeds.

## Reference experiments to design

Use independently sourced data for particle properties and isotope masses; compare primordial abundances to a standard BBN calculation (candidate PRIMAT), stellar behavior to an established stellar-evolution calculation (candidate MESA), and hydrodynamics/gravity to reference problems or established codes (candidate GADGET-4). These names are a reading queue, not yet read source records. Include analytic two-body orbits, controlled shock tubes, conservative split/merge, thermal equilibrium, and synthetic fractal null models. Fix tolerance, domain, seeds and comparison before runs. Separate absence of evidence from measured negative results.

## Resolution matrix

Initial benchmark levels: 360 (legacy), 4096, 16384, 65536 parcels; larger native targets 262144, 1048576 and beyond only after measured resource limits. Fix physical mass and initial continuous distribution, vary mass/spatial resolution and timestep independently, and compare statistics across multiple seeds. No promise of 100x acceleration. Document effective closure validity and numerical error separately.

## Speculative work kept separate

Primordial Reservoir, Intergalactic Pond, Multicentric Cosmogenesis, matter–antimatter domains, alternative information propagation and emergent state spaces are open ideas, not conclusions. Do not assume cold isolated free quarks or faster-than-light signaling as standard physics. Require independently specified dynamics, causal structure and observational discriminants before promoting any variant.

## Agent workflow

Read AGENTS.md and build/BRIEF.md first; run research.py work; open one version branch; reserve IDs before parallel work; separate literature, formal modeling, numerical implementation and independent review. Append evidence, never rewrite a claim to match the result. A failed experiment is a result, not a reason to tune toward the expected picture. Run the official build checks before commits and releases. Keep author approval for formulation changes and merging a version. Record every outstanding task before opening a new research thread.

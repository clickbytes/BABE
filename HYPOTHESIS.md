# BABE — Beyond Atoms, Before Everything: the hypothesis

**Version:** 0.1.0

**Status:** a research programme, not a confirmed theory. Unpublished and not peer reviewed.

This file holds the current formulation and nothing else: no number that a record holds, no history. A change to the statement below is a decision (`decisions/`) with `formulation: changed`; the version that introduced it shows it in [VERSIONS.md](VERSIONS.md). A new result that leaves the statement unchanged is recorded without that field.

## Statement

BABE investigates whether local, conservation-constrained transformations of weighted matter populations can describe the evolution of matter across elementary, nuclear, atomic, chemical, thermodynamic, stellar and gravitational regimes, with observables that converge under numerical refinement. This is a proposed formulation for author review, not an adopted or confirmed physical theory.

## What is assumed

No physical assumptions have yet been adopted as claim records. Candidate assumptions and their domain restrictions are listed in [docs/RESEARCH_PLAN.md](docs/RESEARCH_PLAN.md). Formal adoption requires Q-0001 and a decision record.

## What would refute it

Candidate criteria, to be fixed before the corresponding experiments: violations of applicable conservation laws; failure of preregistered observable convergence under refinement; failure to reproduce independently specified reference problems; or apparent structure that disappears when numerical artifacts are controlled. A missing observation is not automatically a refutation. No simulation alone establishes a cosmological history.

## What is meant by the words

8D + F denotes eight descriptive domains and a hierarchical or fractal analysis, not eight independent spatial dimensions. A weighted parcel represents a population, not an elementary particle. GENESIS is the experimental software, distinct from BABE research versions. A local cloud is not a cosmological spacetime. The engine is the part of the simulator that holds the state, the time stepping and the ledger of conserved quantities; a plugin is one physical law for one regime, with a version; a scenario is a file of initial conditions that names the versions it runs on and cannot change a law (D-0002).

## What remains

1. Q-0001: decide the initial falsifiable formulation and assumptions, with author approval. The author's multi-centre idea is not part of the statement above; which variant of it is kept is the choice in T-0003.
2. Audit and reproduce the historical GENESIS material before accepting its results (T-0002).
3. Specify the engine and the plugin contract (T-0004), then measure the GPU backend against the reference implementation (T-0005).
4. Establish reference models, conservation tests and convergence experiments before testing any scenario of the multi-centre idea: the number of collapse centres (Q-0002), the effect of a supernova on the gas around it (Q-0003), similarity between levels (Q-0006).
5. By reading, beside the simulator: whether the remnant of a first star can seed a galaxy (Q-0004) and which observation would tell the idea from the standard account (Q-0005), with the sources they need (T-0006).

# BABE — Beyond Atoms, Before Everything: the hypothesis

**Version:** 0.1.0

**Status:** a research programme, not a confirmed theory. Unpublished and not peer reviewed.

This file holds the current formulation and nothing else: no number that a record holds, no history. A change to the statement below is a decision (`decisions/`) with `formulation: changed`; the version that introduced it shows it in [VERSIONS.md](VERSIONS.md). A new result that leaves the statement unchanged is recorded without that field.

## Statement

BABE has two parts. Both are proposed for author review and neither is adopted.

**The instrument.** BABE investigates whether local, conservation-constrained transformations of weighted matter populations can describe the evolution of matter across elementary, nuclear, atomic, chemical, thermodynamic, stellar and gravitational regimes, with observables that converge under numerical refinement.

**The idea it is built to test.** The author proposes that the primordial field was very large, large enough for many first stars to form in it independently, and that these first stars seeded the galaxies: each first supernova led to one galaxy, possibly through the black hole it left behind. In the form proposed here the hot early phase of standard cosmology is kept, and the idea says only how galaxies were seeded. The wider forms, in which the field replaces that phase or the observed Universe is one region among many, are kept outside the formulation as open ideas.

No part has evidence yet. Each is recorded as a claim together with what would end it.

## What is assumed

No assumption has been adopted as a claim record. When the formulation is adopted (Q-0001), these candidates become claims of type `assumption`, and every result names the ones it rests on:

1. The simulated region is a local cloud in flat space that does not expand.
2. Gravity is Newtonian and acts at once at any distance.
3. Each regime is described by an effective law with a stated range of validity. No single law from quarks to gravity is assumed.
4. A parcel is a population of matter, not a particle.
5. The hot early phase of standard cosmology took place. The primordial field of the idea is the gas that phase left.

## What would refute it

Each claim carries its own test, under "What would end it" in its record. In short:

| Claim | It ends if |
| --- | --- |
| C-0001, one engine across regimes | state cannot pass a boundary between regimes, or the drift of the ledger does not fall under refinement |
| C-0002, convergence | the observables named before the runs do not converge |
| C-0003, no scheduled event | a stage appears only when a number is set to make it appear |
| C-0004, traced origin | the traced origin differs from a tagged reference |
| C-0005, similarity between scales | it is no more than a null model gives |
| C-0006, cost | the cost at a fixed error is not lower |
| C-0007, many first stars | the number of centres stays at one, or follows the resolution and not the size of the field |
| C-0008, one supernova, one galaxy | a supernova does not trigger a collapse, or the counts cannot be matched one to one |
| C-0009, the remnant as seed | the remnant of a star cannot grow fast enough |
| C-0010, one region among many | untestable until an imprint on something measurable is named |

A missing observation is not automatically a refutation. No simulation alone establishes a cosmological history. A claim for which no deciding observation can be named is untestable, and that is not support.

## What is meant by the words

8D + F denotes eight descriptive domains and a hierarchical or fractal analysis, not eight independent spatial dimensions; space has three dimensions and time one. A weighted parcel represents a population, not an elementary particle. GENESIS is the earlier experimental software, distinct from BABE research versions. A local cloud is not a cosmological spacetime. The engine is the part of the simulator that holds the state, the time stepping and the ledger of conserved quantities; a plugin is one physical law for one regime, with a version; a scenario is a file of initial conditions that names the versions it runs on and cannot change a law (D-0002). A first-generation star is a star formed from gas that no earlier star has enriched. A seed is what a galaxy gathers around. The multi-centre idea is the second part of the statement.

## What remains

1. Q-0001: adopt or change this formulation. Which variant of the multi-centre idea is kept is the author's choice (T-0003). Adoption is a decision record, with the assumptions above recorded as claims.
2. Audit and reproduce the historical GENESIS material before accepting its results (T-0002).
3. Specify the engine and the plugin contract (T-0004; the draft is in [docs/ENGINE.md](docs/ENGINE.md)), then measure the GPU backend against the reference implementation (T-0005).
4. Establish reference models, conservation tests and convergence experiments before testing any scenario of the multi-centre idea: the number of collapse centres (Q-0002), the effect of a supernova on the gas around it (Q-0003), similarity between levels (Q-0006).
5. By reading, beside the simulator: whether the remnant of a first star can seed a galaxy (Q-0004) and which observation would tell the idea from the standard account (Q-0005), with the sources they need (T-0006).

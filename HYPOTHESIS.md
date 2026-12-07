# BABE — Beyond Atoms, Before Everything: the hypothesis

**Version:** 0.14.0

**Status:** adopted on 2026-12-06 by [D-0006](decisions/D-0006.md), which exercised the author's explicit delegation of [T-0007](tasks/T-0007.md). A research programme, not a confirmed theory. Unpublished and not peer reviewed.

This file holds the current formulation and nothing else: no number that a record holds, no history. A change to the statement below is a decision (`decisions/`) with `formulation: changed`; the version that introduced it shows it in [VERSIONS.md](VERSIONS.md). A new result that leaves the statement unchanged is recorded without that field.

## Statement

BABE has two parts, both adopted by [D-0006](decisions/D-0006.md).

**The instrument.** BABE investigates whether local, conservation-constrained transformations of weighted matter populations can describe the evolution of matter across elementary, nuclear, atomic, chemical, thermodynamic, stellar and gravitational regimes, with observables that converge under numerical refinement.

**The idea it is built to test.** The author proposes a primordial field holding only subatomic matter, with no atoms, out of which matter formed as it cooled ([C-0011](claims/C-0011.md)). The field was large enough that matter gathered at many places independently, and the first stars that formed there seeded the galaxies ([C-0007](claims/C-0007.md), [C-0008](claims/C-0008.md)), with matter cycling through more than one generation of centres ([C-0013](claims/C-0013.md)).

The mechanism first offered for the seed is already refuted. [C-0009](claims/C-0009.md) said the seed was the remnant of one first-generation star; a calculation on 2026-12-06 ([C-0017](claims/C-0017.md)) showed it falls short by a factor of at least about 250 for the earliest observed quasars, and [C-0018](claims/C-0018.md) now carries the restricted form, a single object of about 10^4 solar masses. That object is what the standard account already proposes, so on the seed the two accounts have converged, and this part of the idea no longer distinguishes them.

The shared premise is not itself a departure from the standard account, which also has no atoms in the early state. What departs from it are the variants on how many centres there were, whether the field had a beginning, and what the observed expansion is. Those are recorded as separate claims, each with what would end it. [Q-0007](questions/Q-0007.md), answered 2026-12-06, sorted them: [C-0010](claims/C-0010.md), [C-0012](claims/C-0012.md) and [C-0014](claims/C-0014.md) stay **outside** this statement, untestable as they stand -- each would need a stated prediction this project has not produced, not a measurement it lacks. [C-0015](claims/C-0015.md) and [C-0016](claims/C-0016.md) were testable, were compared against the sources [I-0006](iterations/I-0006.md) read, and are refuted. Which variants the project carries was the author's choice, exercised by explicit delegation in [D-0006](decisions/D-0006.md) ([T-0007](tasks/T-0007.md)).

No part has evidence yet.

## What is assumed

Each assumption is a claim record of type `assumption`, adopted alongside the formulation by [D-0006](decisions/D-0006.md). Every result names the ones it rests on:

1. [C-0019](claims/C-0019.md) — the simulated region is a local cloud in flat space that does not expand.
2. [C-0020](claims/C-0020.md) — gravity is Newtonian and acts at once at any distance.
3. [C-0021](claims/C-0021.md) — each regime is described by an effective law with a stated range of validity. No single law from quarks to gravity is assumed.
4. [C-0022](claims/C-0022.md) — a parcel is a population of matter, not a particle.
5. [C-0023](claims/C-0023.md) — space expands, as the standard account has it, and the primordial field of the idea is matter within an expanding space rather than a replacement for it. [C-0015](claims/C-0015.md) and [C-0016](claims/C-0016.md), the two claims that would have withdrawn this assumption, are refuted ([I-0006](iterations/I-0006.md)), so it stands unchallenged.
6. [C-0024](claims/C-0024.md) — the hot early phase of the standard account took place, and the field is the matter it left.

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
| ~~C-0009, the remnant as seed~~ | **refuted on 2026-12-06**: it cannot grow fast enough, by a factor of at least about 250 |
| C-0017, an ordinary remnant is too light | a first star of about 10^4 solar masses, or growth above the Eddington limit |
| C-0018, the seed was one heavy object | no observable tells one heavy seed from many merged remnants |
| C-0011, only subatomic matter at first | nothing expected: it is the standard sequence, and it separates this idea from nothing |
| C-0013, matter cycles through centres | a cycle that appears only when a number is set to make it appear |
| **Outside the statement**, sorted by [Q-0007](questions/Q-0007.md) on 2026-12-06 | |
| C-0010, one region among many | no deciding observation is named yet |
| C-0012, a field with no beginning | it cannot say how the microwave background and the light elements arise without a beginning |
| C-0014, the Big Bang as a local event | it cannot give a background that is the same in every direction from a position away from its centre |
| ~~C-0015, expansion as local motion~~ | **refuted on 2026-12-06** ([I-0006](iterations/I-0006.md)): both measurements it named read isotropic |
| ~~C-0016, redshift from another cause~~ | **refuted on 2026-12-06** ([I-0006](iterations/I-0006.md)): the spectrum is thermal and the time dilation is seen |

A missing observation is not automatically a refutation. No simulation alone establishes a cosmological history. A claim for which no deciding observation can be named is untestable, and that is not support.

What the simulator can reach: C-0001 to C-0007, C-0013, and the mechanism of C-0008. What it cannot: everything about the whole Universe, because it models a local cloud in flat space with no expansion and no light that has a direction.

## What is meant by the words

8D + F denotes eight descriptive domains and a hierarchical or fractal analysis, not eight independent spatial dimensions; space has three dimensions and time one. A weighted parcel represents a population, not an elementary particle. GENESIS is the earlier experimental software, distinct from BABE research versions. A local cloud is not a cosmological spacetime. The engine is the part of the simulator that holds the state, the time stepping and the ledger of conserved quantities; a plugin is one physical law for one regime, with a version; a scenario is a file of initial conditions that names the versions it runs on and cannot change a law (D-0002). A first-generation star is a star formed from gas that no earlier star has enriched. A seed is what a galaxy gathers around. The primordial field is the author's "pond": the early state of matter, before atoms. A centre is a place where matter gathers and ignites.

## What remains

1. ~~Q-0001: adopt or change this formulation.~~ Answered 2026-12-06 by [D-0006](decisions/D-0006.md), which carried the refutation of C-0009 into the choice: C-0018's restricted form is carried in its place.
2. ~~Q-0007: for each variant outside the statement, whether it can state a prediction for the recession of galaxies, the microwave background, the light elements and the early galaxy counts.~~ Answered 2026-12-06 by [I-0006](iterations/I-0006.md): C-0010, C-0012 and C-0014 cannot state one and stay outside; C-0015 and C-0016 could and are refuted.
3. Audit and reproduce the historical GENESIS material before accepting its results (T-0002).
4. Specify the engine and the plugin contract (T-0004; the draft is in [docs/ENGINE.md](docs/ENGINE.md)). The GPU backend is measured (T-0005).
5. Build the ladder of effective models from the pre-atomic state to the first stars, each rung checked against sourced measurements ([D-0007](decisions/D-0007.md); the first rung, nuclear binding energies, is done: [C-0031](claims/C-0031.md)), and establish reference models, conservation tests and convergence experiments before testing any scenario of the family: the number of collapse centres (Q-0002), the effect of a supernova on the gas around it (Q-0003), similarity between levels (Q-0006).
6. ~~By reading: whether the remnant of a first star can seed a galaxy (Q-0004).~~ Answered 2026-12-06 by [I-0003](iterations/I-0003.md): no, not for an ordinary remnant ([C-0017](claims/C-0017.md)); [C-0018](claims/C-0018.md)'s restriction to heavy seeds stands. Which observation would tell the idea from the standard account (Q-0005) remains, with the sources it needs (T-0006).

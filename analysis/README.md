# Analysis guide

How a reader reproduces each number. Every calculation the records or the manuscript quote has a row here: the claim, the script, its inputs, the command and what a run verifies. For a new or revised calculation, update its row in the same change.

## Rules for a calculation

- **Every random computation takes an explicit seed**, written in the script and in the iteration's method.
- **A table is written by its script and never typed.** A test regenerates it and compares it with the saved file; where a second implementation can check the result, it checks the newly generated table, not the saved one.
- **A figure that displays data is generated from the data**, not drawn.
- **An input records where it came from**: its source, its version or access date, and a checksum. Inputs that are not committed are listed in [`data/inputs.tsv`](../data/inputs.tsv).
- **A number is quoted with its denominator, its unit and its date.** A number with a time in it names what the time was.
- **Examples and self-tests are labelled as such**, and a missing input is named, not worked around.

## Guide

One table row per calculation, with these columns: the claim, the script, its inputs, the command, and what a run verifies.

| Claim | Script | Inputs | Command | What a run verifies |
| --- | --- | --- | --- | --- |
| [C-0017](../claims/C-0017.md), and the refutation of [C-0009](../claims/C-0009.md) | [`eddington_growth.py`](eddington_growth.py) | written in the script, each beside its source record: black hole masses and ages from [S-0001](../sources/S-0001.md) and [S-0002](../sources/S-0002.md), first-star masses from [S-0003](../sources/S-0003.md), radiative efficiency from [S-0004](../sources/S-0004.md). Four physical constants, written out. No file is read. | `python analysis/eddington_growth.py`, and `--self-test` for the checks. [`tests/test_eddington_growth.py`](../tests/test_eddington_growth.py) runs both under `python build.py --test`, so the continuous integration checks the calculation on four configurations. | that the e-folding time derived from the constants is 50.1 Myr at an efficiency of 0.1, and 45 Myr without the retention factor; that growing a seed and working back returns it; that no time gives no growth; that an efficiency outside (0, 1) raises an error; and that the heaviest first star in [S-0003](../sources/S-0003.md)'s range still falls short of both measured masses, which is the conclusion itself stated as a test |

| [C-0006](../claims/C-0006.md), and [D-0005](../decisions/D-0005.md) rules 1 and 2 | [`tree_accuracy.py`](tree_accuracy.py) | none read from a file: a Plummer cloud of 512 parcels built by [`engine/scenario.py`](../engine/scenario.py) from the explicit seed 20261206 | `python analysis/tree_accuracy.py`, and `--self-test` for the checks | that the tree reproduces direct summation at an opening angle of zero, which is the reference limit D-0005 rule 1 requires and without which every other error figure is measured against nothing; that a smaller angle is both more accurate and more costly; that halving the angle cuts the error about eightfold, as a centre-of-mass expansion should; that the potential is approximated no better than the force, since both come from one walk; and that a negative angle raises rather than being accepted |

| [C-0006](../claims/C-0006.md), [C-0001](../claims/C-0001.md) and [D-0005](../decisions/D-0005.md) rule 2 | [`walk_coherence.py`](walk_coherence.py) | the same cloud as the row above, from the explicit seed 20261206 | `python analysis/walk_coherence.py`, and `--self-test` for the checks | that walking the tree once for a group examines far fewer nodes; that it is **no less accurate** at the same angle, which is the whole safety argument and would fail if the opening criterion were applied to the group's centre instead of its nearest member; that it costs more interactions, without which the criterion is not conservative and the accuracy check proves nothing; that the reference limit survives grouping; that every parcel lands in exactly one group; and that a negative group size raises rather than being accepted |

| [C-0006](../claims/C-0006.md), [C-0001](../claims/C-0001.md) and [D-0005](../decisions/D-0005.md) rule 8 | [`step_levels.py`](step_levels.py) | the same cloud, seed 20261206, with step levels graded from the local dynamical time; and the two two-body scenarios | `python analysis/step_levels.py`, and `--self-test` for the checks | the arithmetic the correction to rule 8 rests on, that the saving is one over the sum of (fraction at level L)/2^L; that the two integrators agree under uniform levels, which would catch a scheme for mixed levels quietly changing the uniform answer; that the block integrator conserves far better under mixed levels; that mixed levels still cost something, without which the levels are being ignored; and that a graded cloud saves no more force work than its level distribution allows, which would catch parcels being skipped rather than stepped |

| [C-0006](../claims/C-0006.md) and [D-0005](../decisions/D-0005.md) rule 3 | [`convergence.py`](convergence.py) | an independent Plummer draw at each of six sizes from 256 to 8192, same seed 20261206, same total mass, scale and softening | `python analysis/convergence.py`, and `--self-test` for the checks | that the cost of holding a fixed rms force error grows as N^1.6 rather than N log N on this cloud; that this is not an artefact of a sparse angle search, checked against a five-times-finer grid; and that it is not a tail effect of a few close encounters, checked against the median error at a fixed angle |

| [C-0025](../claims/C-0025.md), and [Q-0002](../questions/Q-0002.md) | [`collapse_centres.py`](collapse_centres.py) | a cold, uniform sphere generated by `engine/scenario.py`'s `cold_sphere`, at the sizes, resolutions and seeds fixed in [I-0002](../iterations/I-0002.md)'s Method; no file is read | `python analysis/collapse_centres.py`, and `--self-test` for the checks | the friends-of-friends centre count across a resolution sweep and a size sweep, each point checked for eligibility (energy drift under 1e-2, reaching 0.8 of the free-fall time) before it counts toward the comparison; the self-test checks the free-fall time formula's own scaling, that the grouping correctly separates two synthetic clumps and does not split one, and that a real small run is eligible and returns a sane count |

The first calculation takes no seed and no random number, so it needs no seed value. It works backwards from the measured mass to the seed required, which is why it cannot be tuned to a wanted answer.


## Simulations

A simulation lives in `simulations/<model>/` with a README that states the question it answers, its parameters, the command and the check. Report what the model shows and how sensitive that is to its parameters separately from empirical support: a simulation changes the status of no observation.

<p align="center"><img src="docs/assets/logo.svg" alt="BABE: Beyond Atoms, Before Everything"></p>

# BABE — Beyond Atoms, Before Everything

This is a research compendium. What the project knows is held in records, one file each: claims with their evidence and status, open questions with what would close them, decisions, sources with how far each was read, and outstanding work. Evidence is append-only; a claim changes status and is never reworded to earn one; a wrong claim stays, marked as refuted. Every statement below the title is either a fixed description of this form or computed from those records.

## What the project proposes

<!-- statement -->

The full formulation, with what is assumed and what would refute it, is in [`HYPOTHESIS.md`](HYPOTHESIS.md).

## State

<!-- state -->

## What is happening now

<!-- now -->

## What has been overturned

<!-- overturned -->

## What stands

<!-- standing -->

## What is open, and who has to move it

<!-- open -->

## Recent versions

<!-- versions -->

## What to read

| File | What it is |
| --- | --- |
| [`HYPOTHESIS.md`](HYPOTHESIS.md) | the current formulation |
| [`build/BRIEF.md`](build/BRIEF.md) | the whole state on one page, leading with what was overturned. Start here to review or to resume |
| [`build/paper.md`](build/paper.md) | the paper, assembled from `manuscript/` and the records |
| [`claims/`](claims/README.md) | every claim with its type, status and evidence |
| [`OPEN_QUESTIONS.md`](OPEN_QUESTIONS.md) | where the thinking forks, and what would close each fork |
| [`TODO.md`](TODO.md) | outstanding work |
| [`VERSIONS.md`](VERSIONS.md) | every released version, with its iteration and decision |
| [`CHANGELOG.md`](CHANGELOG.md) | what changed by version, and which way each change cut |

## Explore the element and isotope atlas

The [local HTML atlas](atlas/README.md) compares ionization energies and nuclear binding energies with model predictions. Start with sulfur or deuterium, then explore the underlying observations and residuals.

The [materials research plan](docs/MATERIALS_PLAN.md) extends the same workflow to changes of behaviour across material configurations. The first proposed benchmark asks whether layer stacking predicts the sign of magnetic coupling in bilayer chromium triiodide.

For a quick look, open the [two-example HTML preview](docs/atlas-preview.html) from a local checkout. It opens offline with the recorded comparisons already included.

The [materials geometry preview](docs/materials-preview.html) compares two chromium triiodide layer registries offline. It shows the constructed structures and sources, not a magnetic prediction.

The [dynamic iteration plans](docs/ITERATION_GRAPH.md) show dependencies, independent review and author decisions from the tracked plan history.

[![Chart comparing the evaluated deuterium binding energy with the BABE model](docs/assets/atlas-deuterium.svg)](atlas/README.md)

## Reproducing the numbers

Each number is produced by a command listed in the [analysis guide](analysis/README.md). `python research.py context ID` prints one record and what it rests on; `python research.py check ID` runs the tests a claim names as its evidence.

```sh
python init.py              # once per clone: installs the commit gate and validates
python build.py --check     # before a commit
python build.py --test      # before a version
```

Nothing needs installing: the framework runs on the Python standard library. Anyone, human or agent, who changes anything here reads [`AGENTS.md`](AGENTS.md) first. The reasons for the rules are in [`docs/FRAMEWORK.md`](docs/FRAMEWORK.md).

## Citing

[`CITATION.cff`](CITATION.cff). Cite the tag you read, not the branch.

## Licence

Public domain. Everything written for this project (text, data and code) is dedicated to the public domain under [`CC0-1.0`](LICENSE): no rights are claimed, and anyone may copy, change and use it for any purpose without asking. Third-party material keeps its own licence; it is listed in [`CREDITS.md`](CREDITS.md) and marked file by file in [`REUSE.toml`](REUSE.toml).

If you think I deserve a contribution, please put my name somewhere in credits list. That should warm my heart ♡

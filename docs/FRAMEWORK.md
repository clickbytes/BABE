# The research framework

A way of running a speculative research programme in a repository, with a person as the author of the hypothesis and agents doing most of the analysis, verification and drafting. It was worked out from four projects that arrived at overlapping conventions separately, each rule after something went wrong without it:

| Short name | Repository | What it is |
| --- | --- | --- |
| TM | `clickbytes/time-matters` | HRCM, a mathematical and computational programme: a registry of 224 claims in TOML, written proofs, tests as evidence, direction branches |
| RA | `clickbytes/recurrent-abiogenesis` | a hypothesis paper as a compendium: clues, questions, decisions, tasks and sources as Markdown records, a validator, a generated paper |
| LW | `clickbytes/lifeform-wannabies` | a case-led evidence audit with a manuscript, simulations, pre-registered iteration plans and session handoffs |
| RS | `clickbytes/recurrent-abiogenesis-supplement` | a small illustrated edition: a paper, a supplement, six records and a build that packages it |

How to work day to day is in [AGENTS.md](../AGENTS.md). This document says what the framework is and why.

## 1. The idea in one paragraph

The project's knowledge is not the paper. It is a set of small records with permanent identifiers: what is claimed and on what evidence, what is open and what would close it, what was decided and why, what is owed, what was read and how far. The paper, the README, the task list and the brief are views generated from those records, and one validator refuses a commit in which the views and the records disagree. Work proceeds in iterations that each take one question to a decision, with the prediction written before the result. Nothing is deleted: a wrong claim stays and is marked, because the record of what the project got wrong is the main reason to believe what it currently says.

## 2. Principles, and where each came from

| # | Principle | Came from | Enforced here by |
| --- | --- | --- | --- |
| 1 | **Three kinds of object, three kinds of edit.** Evidence is append-only; a claim changes status, never statement; a reformulation is a dated decision. | RA "How claims are handled"; TM registry (status `refuted`, never deleted) | record kinds; the `ledger` check refuses a deleted record |
| 2 | **An identifier is permanent**, never renumbered and never reused, including for a withdrawn record. | TM registry; RA D-0027; LW D-0001 | `IDS.txt` and the `ledger` check |
| 3 | **Assumed is kept apart from derived.** An input of a model is not a result. | TM (`assumed` vs `derived`/`checked`/`computed`) | the `status` check; `assumes` links |
| 4 | **A status carries what it requires**: `derived` a written proof, `checked`/`computed`/`reproduced` an executable test, `refuted` the counterexample. | TM "Registry of claims" | the `status` and `evidence` checks |
| 5 | **Every claim says what would end it**, written before the result and not reworded after one. | RA D-0040, D-0041 (81 clues carried no falsifier until version 5.136); LW "discriminating test" | the `sections` check |
| 6 | **Novelty is recorded honestly**: `known`, `reformulation`, `new`, `unknown`. | TM (`novelty` field) | the `fields` check |
| 7 | **A source carries how far it was read, and a claim carries whether it was found there.** An abstract supports its own words and nothing more. | RA D-0032 (reading level taken for a check of the clue); LW source rules; RS source cards | source records; the `sources` check refuses `found` on a source that was not read |
| 8 | **The prediction is written before it is looked at, with its date.** | RA (criteria that moved after the result); LW `iterations/` plans; TM iterations | iteration records with a required *Prediction* section |
| 9 | **One iteration takes one question to a decision and ends with one release.** It closes by saying what was decided, what it changes and what it opens, and recommends one next step. | TM "Iterations" and "Closing an iteration" | the `status` check on closed iterations |
| 10 | **What is left undone is written down before the next thread starts.** A thing owed is a record, and the list of them is generated. | RA "The rule that matters most", D-0045 (a 1,580-line hand-written TODO); LW checkpoint in `TODO.md` | task records; generated `TODO.md` |
| 11 | **Every question and task says what it needs**: `data`, `access`, `laboratory`, `field`, `author`, `person`. Only `data` means the project can do it unaided. | RA "Division of labour" | the `fields` check; `research.py work` |
| 12 | **Nothing that describes the project to a reader is written by hand.** A number typed twice drifts. | RA (three hand-written briefings asserted what the records had withdrawn); TM generated status block; RS build | generated README, brief, tables; the `generated` check |
| 13 | **A check that has not been seen to fail is not a check.** | RA `tools/test_check.py` | `tests/test_check.py`: one breaking case per check, and a test that every check has one |
| 14 | **Validate before building**; the build from invalid sources looks finished and is not. | RA `build.py` | `build.py` order |
| 15 | **Every change records which way it cut**: for, against or neutral. | RA revision history (250 against, 26 for at v5.200); LW "toward, away from, or neither" | the `changelog` check; `research.py stat` |
| 16 | **A version number means a change to what a reader is given.** It is `0.Y.Z`: `Y` is the iteration, `Z` an erratum to it. Whether the formulation changed is a decision record and a column of `VERSIONS.md`, not part of the number. Tooling takes no number. | TM "Hypothesis version numbers"; RA D-0044 | the `version` check; `tools/release.py --decide` |
| 17 | **`main` is an index and holds the highest released version; one iteration is one branch `version/0.Y` and one version, released by its merge into `main`. Nobody pushes a version tag.** | RA D-0044 (a tag pushed by hand released three tooling versions as versions of the paper) | the `branch` check; `tools/release.py --open`/`--close`; `.github/workflows/release.yml` |
| 18 | **Every number is reproducible from a command**: explicit seed, pinned inputs with checksums, a table written by its script, a test that regenerates it. | TM `check --release`, `uv.lock`, seeds; LW checksums and commands; RA analysis guide | `analysis/README.md`; the example claim and its tests |
| 19 | **A cold start is cheap.** One generated page gives the state; one command gives one record and what it rests on. | RA `build/BRIEF.md`; TM `context D3-010` (253 tokens against 1,456); LW session checkpoint | `build/BRIEF.md`; `research.py context` |
| 20 | **The pass that finds a gap does not fill it**, and the pass that marks does not correct. | RA "How corrections are handled" | convention (AGENTS.md) |
| 21 | **The author decides scope, variants and anything shown to others; such a thing is put as a choice between stated options.** | RA "Division of labour"; TM minor releases need the author's approval | tasks of sort `decide` |
| 22 | **The conventions have a procedural form**, kept in the repository so that they travel with a clone. | RA `.claude/skills/` | `.claude/skills/` |

## 3. The records

Six kinds. Each is one Markdown file with a small frontmatter block and fixed sections; [tools/records.py](../tools/records.py) is the one place that defines them.

| Kind | Id | Answers | Status values |
| --- | --- | --- | --- |
| claim | `C-NNNN` | What is stated, of what type, on what evidence, and what would end it? | `assumed`, `reported`, `checked`, `reproduced`, `computed`, `derived`, `open`, `refuted`, `withdrawn` |
| question | `Q-NNNN` | Where does the thinking fork, what would close it, what does it need, what does it block? | `proposed`, `open`, `answered`, `closed` |
| decision | `D-NNNN` | What was reformulated or ruled, in what context, and what would reverse it? | `accepted`, `superseded` |
| task | `T-NNNN` | What is owed, of what sort (`work`, `decide`, `blocked`), needing what? | `open`, `done`, `dropped`, `superseded` |
| source | `S-NNNN` | Which publication or dataset, read how far, with what limits? | reading level: `fulltext`, `abstract`, `extract`, `secondary`, `not read` |
| iteration | `I-NNNN` | Which question, what prediction, what method, what result, what decision, what next? | `planned`, `running`, `closed`, `abandoned` |

A claim's `type` is one of `assumption`, `observation`, `computation`, `theorem`, `conjecture`. That covers both a mathematical programme (theorems with proofs, computations with tests) and an empirical audit (observations with sources).

**What is deliberately not a kind.** The earlier projects have more: threads, conjectures, a register of entities, cases, an index of objects. Those belong to their subjects. A project adds a kind when it needs one: a folder, an entry in `KINDS`, a template, and a breaking case in the test. The six here are the ones all four projects had in some form.

## 4. The cycle

```
question ──► `--open 0.Y` from main: branch version/0.Y, prediction written first ──► work ──► result
                                                                             │
   next question ◄── what it opens ◄── decision ◄── claims recorded, question's status set
                                           │
                             changelog entry with its direction ──► `--close` on version/0.Y
                                                                             │
                                          author merges version/0.Y into `main` ──► release, tag v0.Y.Z
```

Three rhythms sit on top of the single iteration, from TM: about every third iteration consolidates instead of deciding; a review of the whole programme precedes every change to the formulation; a writing iteration assembles finished results into the manuscript when a direction has met its exit criteria. An outside review is integrated corrections first, additions second (RA `audit-integrate`).

## 5. What is generated, and from what

| Output | From | Purpose |
| --- | --- | --- |
| `README.md` | `tools/readme-template.md` and the records | the public face. The template holds a fixed description of the form and markers, no number, no date and no verdict (the `readme` check); the state, what is happening now, what was overturned, what stands, what is open and the recent versions are computed |
| `VERSIONS.md` | `CHANGELOG.md`, iteration and decision records, the address in `CITATION.cff` | one line per released version: date, iteration, question, decision, whether the formulation changed, the way it cut, links to its tag and release. No tag is read, so it can be checked in a shallow clone |
| `build/BRIEF.md` | the records and the changelog | the state on one page, leading with what was overturned |
| `build/paper.md` | `manuscript/` in the order of `ORDER.txt`, with marker lines replaced by tables | the paper |
| `OPEN_QUESTIONS.md` | `questions/` | the forks and what closes each |
| `TODO.md` | `tasks/` | what is owed, partitioned by who can move it |
| `claims/README.md` | `claims/` | the index of claims |

The generated files are committed, so that a reader on the web and an agent on a fresh clone see the state without running anything, and the validator compares them with the sources so that they cannot go stale.

## 6. Where the four projects differed, and what was chosen

| Fork | TM | RA | LW | RS | Chosen here | Why |
| --- | --- | --- | --- | --- | --- | --- |
| Record format | one TOML file per direction | one Markdown file per record | Markdown records (target) | Markdown records | **Markdown, one file per record** | three of four; a record needs prose sections (falsifier, comparison with the source); one file per record merges cleanly across branches. TM's fields (`novelty`, `assumes`, `evidence`, `proof`) are carried over as frontmatter |
| Tooling | `uv`, `pytest`, NumPy | standard library only | Python, Pandoc | Python, a browser | **framework on the standard library; analyses may add dependencies in `pyproject.toml`** | the framework must run on any machine with nothing installed; a computational project still pins its own environment. Tests are plain `unittest` and also run under `pytest` |
| Release | a pushed tag | merge of `next` into `main` | tags | merge of an edition branch, then a tag | **merge of a branch `version/0.Y` into `main`; the pipeline tags; no `next`** | RA changed to a release by merge at version 5.200, after tags pushed by hand on 2 December 2026 released tooling as versions of the paper. One branch per iteration, as RS has one per edition, removes the long-lived integration branch and makes the branch a record of its iteration |
| Version scheme | `X.Y.Z` with meaning | `5.200`, one number per pass | `v0.6.10` | editions `v0.2` | **`0.Y.Z`: `Y` the iteration, `Z` an erratum to it; a change of the formulation is a decision record and a column of `VERSIONS.md`** | the number says which iteration a reader holds, and the one fact a number cannot carry honestly, whether the hypothesis moved, is stated where it can be argued |
| Outstanding work | hand-written `TODO.md` | task records, generated list | hand-written checkpoint | none | **task records, generated list** | RA's hand-written list reached about 1,580 lines and repeated itself |
| Paper | Markdown and LaTeX, built with Pandoc | own assembler, printed by a browser | Pandoc | own build | **an assembler to Markdown; the print step is the project's choice** | every project needs assembly from sections and records; how it is printed depends on the machine and the field |
| Language | English; Polish archive kept | English; Polish originals kept | English | English | **English repository; conversation in any language** | all four agree |

## 7. What the boilerplate leaves out, on purpose

- **Typesetting as part of the validated build.** `build/paper.md` is the output. `tools/render.py` prints it to HTML and PDF with Pandoc (when present) and a headless browser, stamped as a draft with the commit; `python tools/render.py --hello` proves the toolchain on one page, and the `docs` job of `ci.yml` runs it on a runner. A project that needs LaTeX-grade formulas adds that as its own step. Bibliography rendering, several documents from one set of records and numbers taken into prose from the records are not done.
- **Subject-specific kinds, grades and scales** (clue grades, evidentiary levels, the four meanings of *new*). They are the content of a project, defined by its decisions.
- **A register of evidence gaps** (RA `EVIDENCE_GAPS.md`). The obligations that stand in its place are in AGENTS.md; a project that accumulates a negative record large enough to count makes it a kind.
- **A second, blind grading** (RA `tools/grader.py`) and **a popular summary written by a model** (RA `tldr`). Both are worth having once there is something to grade or summarise.
- **Errata to an older version than the highest.** Only the highest released version can take an erratum, as `0.Y.Z` on its own branch; fixing `0.Y` after `0.(Y+1)` has been released is not implemented, because it needs a branch from a tag and a rule for what then happens to `main`. A project that needs it writes that rule as a decision first. `--open` opens only the next `0.Y`.
- **Machine-specific rules** (identity checks before a push, shell quirks). They belong in the project's own AGENTS.md.

## 8. Extending it

- **A new check:** write the function in `tools/check.py`, add it to `CHECKS`, add its breaking case to `tests/test_check.py`. The suite refuses a check without a case.
- **A new kind:** an entry in `KINDS` in `tools/records.py`, a file in `templates/`, a folder, and where it should show, a table in `tools/generate.py` with its marker.
- **A new generated view:** a function in `tools/generate.py` and its path in `outputs()`. The validator then keeps it current without further work.
- **A changed rule:** a decision record that names the rule and the evidence. The rules are records like everything else.

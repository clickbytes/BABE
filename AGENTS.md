# Working in this repository

Whoever you are, a person or an agent, read this before changing anything. Why each rule exists is in [docs/FRAMEWORK.md](docs/FRAMEWORK.md); this file is how to work.

## Start or resume a session

1. Read [build/BRIEF.md](build/BRIEF.md). It is generated, it holds the state in computed numbers, and it leads with what has already been overturned.
2. Run `python research.py work`. It lists what the project can do unaided (`data`) apart from what waits for the author or for someone outside.
3. Inspect `git status --short --branch` and compare it with what you were told. If the branch has moved, read the intervening commits before repeating work. Preserve other contributors' edits.
4. Open only the records of the task in hand: `python research.py context ID` prints one record and what it rests on.

## The rule that matters most

**When a new thread opens while something is unresolved, write the unresolved thing down before going further.** A thing owed is a task (`python research.py new task "TITLE"`); a fork in the thinking is a question. Record it even when it looks trivially resumable.

## What each kind of record is

| Kind | Folder | What it holds | What may change |
| --- | --- | --- | --- |
| claim | `claims/C-NNNN.md` | one statement, its evidence, the competing reading, what would end it | its status, never its statement |
| question | `questions/Q-NNNN.md` | a fork in the thinking, what would close it, what it needs | status; dated lines are appended |
| decision | `decisions/D-NNNN.md` | a reformulation of the hypothesis, a criterion, a falsifier, a definition, or a rule of this repository | nothing; a later decision supersedes it |
| task | `tasks/T-NNNN.md` | a thing owed | status, with a line saying by what |
| source | `sources/S-NNNN.md` | one publication or dataset and how far it was read | its reading level, as it is read further |
| iteration | `iterations/I-NNNN.md` | one question taken from a prediction to a decision | filled in order; the prediction is fixed before the result |

`python research.py new KIND "TITLE"` makes one from its template with the next identifier. `python research.py set ID FIELD VALUE` changes one field and is undone if the validator refuses it. An identifier is never reused and a record is never deleted.

## How claims are handled

- **Evidence is append-only. Claims change status. The hypothesis gets reformulated.** These are three kinds of object and are not edited as if they were one.
- **Assumed and derived are kept apart.** An input of a model is a claim of type `assumption`; a result names the assumptions it rests on in `assumes`.
- **A claim is not reworded to earn a status.** If the statement was wrong, it becomes `refuted` or `withdrawn` and a new claim says the right thing.
- **Novelty is recorded honestly**: `known`, `reformulation`, `new` (not found in a literature search the record describes; not a claim of priority) or `unknown` (no search yet). Most mechanisms have precedents.
- **Do not introduce a parameter only to fit an expected result.**
- **Never add a claim to the manuscript prose.** Add the record; the table follows.

## How sources and numbers are handled

- A source carries its **reading level**: `fulltext`, `abstract`, `extract`, `secondary` or `not read`. **An abstract supports its own words and nothing more.**
- A claim carries a mark saying whether its statement was found in what was read of its source: `found`, `found in part`, `differs`, `not found`, `not compared`. `not compared` is an honest value and `found` on a guess is not. `not found` is not *false* and `found` is not *true*.
- **The pass that marks does not correct, and the pass that finds a gap does not fill it.** A correction is its own pass.
- A figure is quoted with its denominator, its unit and its date. An absence carries the queries used to look for it.
- A measured negative and a missing observation are different things; say which one it is.
- Repeated reporting of one observation is not independent replication.
- Every number in the manuscript comes from a record or from a script listed in the [analysis guide](analysis/README.md). A number typed twice drifts.

## An iteration

One iteration takes one question to a decision, lives on one branch `version/0.Y` and ends with one release, `0.Y.Z`.

For each new iteration, maintain its [dynamic dependency graph](docs/ITERATION_GRAPH.md). Put work, review and author decisions on separate gates where they can proceed independently. Append evidence and real review outcomes as work changes state. The graph does not replace the prediction commit or give authority to make an author decision.

1. Open it from `main`: `python tools/release.py --open 0.Y --question Q-NNNN`. It makes the branch, sets the version to `0.Y.0` and makes the iteration record. Write the **prediction before the result**, with what each outcome would mean, and commit it on its own.
2. Do the work on the branch, or on `research/<topic>` branches that enter it. Record the method: entities, inputs with version or checksum, the command, the seed.
3. Close it: fill *Result*, *Decision* and *What it opens*; record the claims; set the question's status; add the changelog entry with the way it cut. Recommend one next question and say why it has priority.
4. Report to the author in the same order: what was decided, what it changes in the hypothesis, what it opens.

About every third iteration consolidates (turns `checked` claims into `derived` ones, searches the literature for claims whose novelty is `unknown`); a review of the whole programme for errors, drift and overclaims comes before every change of the formulation.

## Branches and versions

| Branch | What it is | What may be done to it |
| --- | --- | --- |
| `main` | an index: it always holds the highest released version, and its version is always *released* | only the author's merge of a `version/0.Y` branch, by pull request, always as a merge commit. That merge is the release |
| `version/0.Y` | one iteration and one version, `0.Y.Z`; exactly one is open at a time | the work of that iteration, and the merges of `research/*` branches. Closed with `--close`, then merged into `main`. It stays after the release; the truth about a version is its tag `v0.Y.Z` |
| `research/<topic>` | a parallel thread | work freely; it enters the open `version/0.Y` branch, never `main` |

There is no `next`. A version is *in progress* until `CHANGELOG.md` has a section for it and *released* once it has; both are read from the files, and the `branch` check warns, and fails nothing, when `main` is in progress or `version/0.Y` holds another number.

- **Push no version tag.** The pipeline sets it when `version/0.Y` is merged into `main`. A tag and a branch never share a name.
- **A research branch carries no version number** and enters the open version branch. After a merge run `python build.py` and commit what it regenerates; never join a generated file by hand. Where generated files conflict, take either side, resolve the conflict in the sources, then build.
- **Reserve identifiers on the open version branch before parallel branches make records**, or two branches will give the same number to different things.
- **The number is `0.Y.Z`.** `Y` is the iteration and `Z` an erratum to it. Whether the formulation changed is not in the number: it is the field `formulation: changed` of a decision record, and a column of [VERSIONS.md](VERSIONS.md). A change of the formulation needs the author's approval of the pull request. Tooling and rules take no number.
- Close a version with `python tools/release.py --close` on its branch: it needs a closed iteration of that version and a non-empty *Unreleased* in the changelog.
- Merge with a merge commit, never squash or rebase, so that the iteration's history stays on `main`; set the repository to allow merge commits only.

## Before a commit, before a version

```sh
python build.py --check     # before every commit; the gate runs it too
python build.py --test      # before a version: every suite, each seen to pass on its own
```

- **Never hand-edit a generated file**: `README.md`, `TODO.md`, `OPEN_QUESTIONS.md`, `claims/README.md`, everything under `build/`.
- One substantive change per commit. The message says what was overturned, not only what was added.
- A command that gates a commit is never piped through a filter, and commit and push are joined by a condition (`&&`), never by a semicolon.
- After a change of status, read `python research.py stat` before writing the message: the record and the report of it are one step.
- Verify the remote branch points to your commit before reporting that something is published.

## Division of labour

- **The author's part**: scope, which variant of the hypothesis to keep, contact with other people, and anything that puts material in front of others. Put such a thing as a task of sort `decide`: a choice between stated options with their costs, never an open problem.
- **The project's part**: analysis, verification, drafting, keeping the record consistent, and proposing criteria and falsifiers.
- Treat a suggestion as a hypothesis to examine. If the evidence points elsewhere, say why. When two explanations fit one observation, name the measurement that would tell them apart.

## The clickbytes index

This project is one of several compiled into the README of [clickbytes/clickbytes](https://github.com/clickbytes/clickbytes). The index runs `python tools/findings.py` on a clone of `main` and ranks what it prints; it reads nothing else. So what reaches the index is what the records say: a claim's title, type, status, novelty and the start of its *Statement*.

- **Write a claim's title so that it stands alone**, outside this repository: it is what the index shows.
- **Keep `tools/findings.py` when updating the tooling.** Its shape, `clickbytes-findings/1`, is a contract with the index: a key is never removed or renamed under that number. `tests/test_findings.py` holds it.
- On a push to `main`, `.github/workflows/findings.yml` tells the index to compile again. Without the secret `CLICKBYTES_DISPATCH_TOKEN` it does nothing, and the index picks the change up on its daily run.

## Language

The repository is written in English. Working conversation may be in another language; sources in their original language stay as they are, with an English version beside them where one is needed.

## Dividing work among models

Any piece of work here may be coordinated and split into parts small enough that each part goes to the agent whose capabilities fit it. This is about which LLM does what. The aim is a matched split, not the most agents: a cheap model on a task it can do reliably, a stronger model where judgement is needed, and an independent review over both.

**Roles.**

| Role | Typical model | Gets | Never does |
| --- | --- | --- | --- |
| **Orchestrator** | the strongest model in the session | the whole task; splits it; reserves identifiers; creates branches and records; runs validators and tests; commits and pushes; merges reports | delegates a decision that belongs to the author |
| **Executor** | small, fast model (e.g. Haiku) | one precise packet: named files, named sections, the exact change, the facts it may use | git, builds, record creation, editing outside its packet, inventing numbers |
| **Writer and reader** | mid-tier model (e.g. Sonnet) | reading sources into a facts file; drafting one coherent document from facts | review of its own output |
| **Reviewer** | strongest model (e.g. Opus), not the one that wrote | read-only check of a wave against the facts, the rules and the intent | edits; it reports defects by severity (critical / should-fix / nit) with exact corrections |
| **Red team** | strongest model | asks whether the result itself presumes an answer, or claims more than its evidence | edits |

**Rules for a split.**

1. **Facts first.** Before executors write, one file of verified facts (sources with reading level, DOIs checked, quotes exact) is made and reviewed. Executors cite only from it; what is not in it is written as house wording or not at all.
2. **One file, one owner per wave.** No two agents edit the same file at the same time. Records that take identifiers are created by the orchestrator, never by parallel agents.
3. **Precise packets.** Each executor prompt names the file, the section, the exact text or its required content, the marker convention of the repository, and the report it must return (file, section, one sentence per change). A packet that needs judgement goes to a stronger model, not to an executor with a vague brief.
4. **Read-only means read-only.** Executors may use read-only commands to find things; they never run git, builds or record tools.
5. **Few at once.** At most about five agents run in parallel; work proceeds in waves, each followed by validation.
6. **Every wave is reviewed by a model that did not write it.** An audit by executors is sample-checked (about 10% of rows); above about 15% errors, that part is redone.
7. **Known failure modes of small models**, to check for in review:
   - editing generated files,
   - writing into the wrong file (a summary instead of the record),
   - forcing a single answer where the honest answer is "ambiguous",
   - inserting notes inside tables, headings or front matter,
   - inventing content where the brief had a gap,
   - writing version numbers on research branches.
8. **Record the split.** A split that outlives the session is a task (or a plan file) naming the packets, their owners and their reviews, so that another session can resume it.
9. **The author's part stays the author's.** A change of formulation, a release, or anything listed as the author's is decided by the author, or explicitly delegated, and the delegation is recorded.

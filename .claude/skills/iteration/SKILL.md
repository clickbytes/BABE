---
name: iteration
description: Use when starting, continuing or closing a research iteration, including when the user says "zacznij iterację", "weźmy kolejne pytanie", "kontynuuj badania", "zamknij iterację", or asks for the next research step without naming one.
---

# One iteration: one question taken to a decision

## Open

1. Read `build/BRIEF.md` and `python research.py work`. If the user named no question, take the first one in *What remains* of `HYPOTHESIS.md` that needs only `data`.
2. From `main`, with no other `version/*` branch in progress: `python tools/release.py --open 0.Y --question Q-NNNN`. It makes the branch `version/0.Y`, sets `0.Y.0` and makes the iteration. Parallel threads are `research/<name>` branches that enter this one, never `main`.
3. **Write the prediction before computing anything**: what each outcome would mean, the eligibility rule, the comparison. Commit it on its own, so that its date is in the history.
4. Write the method: entities, preparation, observables; inputs with version or checksum; the command; the seed.

## Work

- Treat the user's suggestion as a hypothesis to examine. If the evidence points elsewhere, say why.
- Follow data at the unit actually observed. Distinguish a measured negative from a missing observation.
- A failed attempt records how it failed and what would complete it.
- If something else comes up, make it a task or a question before going on.

## Close

1. Fill *Result* (what it establishes and which assumption still limits it), *Decision* and *What it opens*.
2. Record the claims (skill `record`); set the question's status and `answered_by`.
3. Add the changelog entry under *Unreleased*, with `[for]`, `[against]` or `[neutral]`, saying what was overturned.
4. Update the row of the analysis guide and *What remains* in `HYPOTHESIS.md`.
5. Set the iteration `closed` with its date; `python build.py --check`. If the iteration moved the formulation, record the decision with `formulation: changed`.
6. Close the version: skill `version-bump`.
7. Report to the author in this order: what was decided, what it changes in the hypothesis, what it opens, and the one question recommended next with the reason it has priority.

Do not fill a gap in the same pass that finds it: the repair is its own iteration or its own decision.

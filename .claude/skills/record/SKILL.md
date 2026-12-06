---
name: record
description: Use when adding or changing a claim, question, decision, task or source in this repository, including when the user says "dopisz twierdzenie", "dodaj pytanie", "zapisz to jako rekord", "zanotuj to na później", or asks for something to be recorded rather than discussed.
---

# Adding or changing a record

Records are the source of truth; the tables of the paper, the README and the lists are rendered from them. **Never add a claim to the manuscript prose and never edit a generated file.**

## Steps

1. Decide the kind. A statement that can be checked is a **claim**. A fork in the thinking is a **question**. A reformulation of the hypothesis, a criterion, a falsifier or a definition is a **decision**. A thing owed is a **task**. A publication or dataset is a **source**.
2. `python research.py new KIND "TITLE"`, with fields as `--field value` (for example `--type observation --sources S-0003`). It takes the next identifier and registers it in `IDS.txt`.
3. Fill every section the template shows. The validator refuses a record whose carrying sections are empty.
4. `python build.py`, then read `python research.py stat` before writing the commit message.

## For a claim

- One statement. If it needs "and", it is probably two claims.
- Set `type` and `status` together: an input is `assumption` / `assumed`; a proved result is `derived` and names its `proof`; a result verified by a test is `checked`, `computed` or `reproduced` and names its `evidence` as `tests/file.py::test_name`.
- **Compare it with its source before recording it.** `statement_check` is `found`, `found in part`, `differs`, `not found` or `not compared`, and *Against the source* says what text it was compared with and what in the statement is not there. `not compared` is honest; `found` on a guess is not. A source read only as an abstract supports the abstract's words and nothing more.
- Write *What would end it* now, before any result.
- Record `novelty` honestly; `new` needs a literature search described in the record.

## Changing a record

- `python research.py set ID FIELD VALUE` for one field. It is undone if the validator refuses it.
- A claim changes status, not statement. If the statement was wrong: status `refuted` or `withdrawn`, and a new claim.
- A decision that reformulates the hypothesis says `formulation: changed`; every other decision says `unchanged`. `VERSIONS.md` shows the column, so a version that moved the hypothesis without such a decision reads as one that did not.
- A decision is never edited: make a new one with `supersedes`, and set the old one's `status` to `superseded` and its `superseded_by`.
- A task is closed with a line under *Where it stands* saying by what, then `set T-NNNN status done`.

---
name: version-bump
description: Use when closing a version on its branch `version/0.Y`, including when the user says "zamknij wersję", "podbij wersję", "wydaj to", "zrób release", or when an iteration has just been closed.
---

# Closing a version

A version number means a change to what a reader is given. Tooling, rules and tasks take none.

1. Be on `version/0.Y`, with every research branch for this iteration merged, the iteration `closed` and `python build.py` run after the last merge.
2. Is a version owed? Read *Unreleased* in `CHANGELOG.md`. If it is empty, nothing is owed: stop.
3. The number is already set: `--open` made it `0.Y.0`. `Y` is the iteration and `Z` an erratum, so there is nothing to choose. Whether the formulation changed is a decision record with `formulation: changed`: check that it exists when the iteration moved the hypothesis, and that it does not when it did not.
4. `python tools/release.py --close`. It needs the closed iteration and a non-empty *Unreleased*; it moves *Unreleased* under the new heading and dates the citation.
5. `python build.py --test`. Never pipe it through a filter.
6. Commit, push `version/0.Y`, and open the pull request to `main`. The description is the changelog section, led by what was overturned.
7. **Stop there.** The author merges it with a merge commit. A change of the formulation waits for their approval. Push no tag: the pipeline sets it when the merge lands.
8. After the merge, confirm that the release exists and that the tag points to the merge commit before reporting publication.

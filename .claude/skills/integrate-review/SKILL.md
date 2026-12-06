---
name: integrate-review
description: Use when the user pastes an audit, a referee report, an outside review or the answer of another assistant about this project, including "wklejam recenzję", "zintegruj audyt", "co z tym zrobić", or brings results from another conversation.
---

# Integrating an outside review: corrections first, additions second

1. Save the review whole and unchanged under `reviews/`, dated, with where it came from. It is a source, and a report from another assistant is a **secondary** source until its statements are found in what it cites.
2. List its points. Sort each as: a correction to an existing record, a gap it names, an addition it proposes, or a judgement for the author.
3. **Corrections first.** For each: find the record, compare with the source, and change its status or its mark. A wrong claim becomes `refuted` or `withdrawn`; it is not reworded.
4. **Gaps second, as records, not as repairs.** A gap is a question or a task. The pass that finds a gap does not fill it.
5. **Additions last**, and only once no comparison the review asked for stands undone. Each is recorded like any other claim, with its own source check.
6. Judgements for the author become tasks of sort `decide`, each put as a choice between stated options with their costs.
7. Write the changelog entries with the way each cut, and in `reviews/README.md` note for each point of the review whether it was acted on and where.
8. `python build.py --check`, then report: what the review overturned, what it opened, what waits for the author.

# Atlas data

`worked-examples.json` holds the two retrospective comparisons used in the atlas. Regenerate it with `python -m atlas.examples` after obtaining the exact inputs named in [the manifest](../inputs.tsv). It contains a source fingerprint for each comparison and uses reference minus prediction as the signed residual.

The full source files and retained normalized snapshots are local under `external/`. The Git-tracked input manifest records the upstream locators, versions and SHA-256 digests. See [the source notes](../../docs/ATLAS_FACTS.md) for what was checked, including the distinction between evaluated, estimated and theoretical values.

The local server writes user-saved experiment definitions to `runs/`. The run names are content hashes. Inspect their questions and results before deciding which run records to commit.

# Verify a matched CrI3 SCF pair

The [paired packet reader](../analysis/cri3_pair_packet.py) connects two separately parsed logs to matching input decks and a single ordered geometry. It does not launch Quantum ESPRESSO. The [automated tests](../tests/test_cri3_pair_packet.py) use artificial SCF logs and dummy executable, lock and UPF bytes. They do not generate or validate a production CrI3 outcome.

## What the packet binds

The schema is `babe-cri3-paired-scf/1`. Its pair and anchor IDs identify a matched comparison. The hashed geometry manifest supplies the cell, the atom order, the layer assignment and the Cr-plane distance. Do not copy a second version of those coordinates into the packet.

- `shared` describes the executable, lock and Cr/I UPFs by relative path and SHA-256. These identify the bytes in the packet, not an attestation that someone ran them.
- `runs.parallel` and `runs.antiparallel` provide distinct job directories, input, stdout, stderr, exit status, UTC timestamps and recorded spin seeds. File paths and hashes must match the packet root and each run's own directory.
- `parser` names the QE 7.6 SCF reader. `target` selects internal energy, AFM minus FM, and meV per Cr for the four-Cr cell. Do not substitute QE's tagged free energy under smearing. The result retains both energy fields.

The verifier compares supported QE decks in the exact text form used by this project. It checks the cell and ordered Cartesian coordinates independently against the hashed geometry, then permits only the initial upper-layer seed and unique job prefix to change between decks. Decks that omit a real SCF, reuse a restart or fix the magnetization are ineligible. Captured local moments, not the initial seeds, decide whether the two required final orders were observed. Unexpected syntax is not assumed to be equivalent.

Passing the pair check means the decks and logs match the **packet-declared geometry and method**. The freeze described below separately binds that geometry to the reviewed monolayer and registry, and pins the real toolchain. A self-consistent substitution of geometry and both inputs cannot pass that independent freeze.

The result contains the paired difference in Ry per cell and meV per Cr, both SCF error estimates, both sets of site moments and the hashes it checked. The conversion constant is pinned to [CODATA 2022](https://physics.nist.gov/cgi-bin/cuu/Value?rydhcev). The separate `resolution` helper abstains if the absolute difference is at or below either the declared uncertainty or the precommitted minimum resolution. A test deliberately gives free and internal energy differences opposite signs. The reported difference follows the registered internal-energy target.

## How to verify before using a result

```sh
python -m unittest -v tests.test_cri3_pair_packet
```

The tests cover tampered hashes, changed settings or geometry with valid replacement hashes, swapped outputs, state collapse, nonconvergent and ineligible inputs, normalization and near-zero abstention. An internally consistent packet is not proof of actual execution or fresh scratch state. A trusted runner must create the isolated directories, capture the real process completion and track the artifact identity before any formal scoring.

## Frozen numerical ladder

The [calculation protocol](CRI3_PILOT_PROTOCOL.md) defines a seven-rung numerical check per registry. The input-only API shares the entire input-validation path with completed pairs but rejects stdout, stderr, exit statuses and timestamps in prospective run records. Prospective runs contain only `job_dir`, `input` and `seed`. This is not a way to make an old, completed calculation prospective.

```sh
python -m analysis.cri3_ladder_cli inspect A/input-pair.json
python -m analysis.cri3_ladder_cli freeze design.json frozen.json
python -m analysis.cri3_ladder_cli replay frozen.json outcomes.json
python -m unittest -v tests.test_cri3_ladder
```

In the design, give `schema: babe-cri3-ladder-design/1`, the `anchor_id`, a reviewed model SHA-256 from the input inspection, and decimal strings for `spacing_angstrom`, `floor_mev_per_cr` and `min_abs_cr_moment`. The `rungs` list names A, K, W, R, V, S and C in order. Each entry has a `rung`, an input-only `packet` path relative to the design, and a `numerics` object with string values for `k_grid`, `ecutwfc_ry`, `ecutrho_ry`, `degauss_ry`, `conv_thr_ry` and `vacuum_angstrom`. Use the explicit automatic grid form, such as `8 8 1 0 0 0`. These declarations are checked against the actual decks. The schedule enforces the named one-factor changes and then the combined confirmation. Neither a missing setting nor a duplicate numerical rung is an acceptable substitute.

The CLI checks the reviewed atomic structure independently, fixes the QE/lock/UPF digests, and refuses to overwrite a freeze. Vacuum changes move the common z origin in the resulting cell but do not change relative atomic positions or in-plane lattice vectors. The structure fingerprint ignores only this origin and outside gap; the full geometry and deck hashes are still frozen separately for each rung. The model fingerprint masks the numerical controls but retains the physical settings, including Hubbard parameters and spin seeds.

The outcomes index uses `schema: babe-cri3-ladder-outcomes/1` and a list of `rung` plus completed `packet` paths. Replay reads both logs for each rung, uses the frozen moment threshold, rejects reused stdout and keeps reasons for incomplete or unresolved comparisons. At the two narrowest widths, internal and tagged energies must support the same clear sign. The last rung changes several numerical factors together, so a discrepancy there is not attributed to smearing alone. The sequential sensitivity envelope is not a confidence interval or a bound beyond the tested settings. A successful command can return `incomplete` or `unresolved` in its report; consumers must check the reported status before using a sign. Place changed U, spacing or SOC cases in a separate model-sensitivity record.

Keep the preparation work on [the T-0017 graph](../build/graph-plans/T-0017.html) separate from the formal iteration. Do not run or score the commissioning pair before the [author's branch decision](../tasks/T-0018.md) and separately committed prediction. A pair that passes this layer is still not a converged scientific sign until the [numerical ladder and sensitivity gates](CRI3_PILOT_PROTOCOL.md) pass.

## Next packet: launch provenance

The graph makes launch provenance a separate prerequisite of commissioning. The next implementation should be exercised with a harmless fixture process, not QE. Have the runner verify that its current inputs match the reviewed manifest before it starts a process. For formal numerical rungs that includes the frozen input hashes. Record the manifest digest, exact executable and arguments, input digest and fresh job directory in a launch receipt. After process exit, attach the actual exit status and captured stdout and stderr hashes to that same receipt. An independent reviewer checks the link to the committed prediction and rejects scoring if the receipt is absent or mismatched.

The fixture test should cover a successful launch, nonzero exit, an attempt to reuse a job directory, a deck changed between freeze and launch, and a valid-looking stdout copied from another job. This is a workflow and provenance check. A self-consistent set of digests supplied by the same party is not independent proof of when a run happened.

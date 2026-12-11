# CrI3 Quantum ESPRESSO setup check

The setup check asks if QE can initialize four input decks. It does not answer [Q-0011](../questions/Q-0011.md), calculate the energy difference, or establish that a spin seed is a stable converged state.

## Pinned inputs

Use the constructed geometries from [S-0028](../sources/S-0028.md) with the Wang translation frame [S-0026](../sources/S-0026.md). The smoke geometry has mean Cr-plane spacing 6.8 Å and an empty outside gap of 15 Å. These are geometry-test inputs only.

The two [PSlibrary files](../sources/S-0029.md) are PBEsol PAW, scalar-relativistic. Download them into a local directory, not into tracked source control.

| UPF file | SHA-256 of downloaded bytes |
| --- | --- |
| [Cr.pbesol-spn-kjpaw_psl.1.0.0.UPF](https://pseudopotentials.quantum-espresso.org/upf_files/Cr.pbesol-spn-kjpaw_psl.1.0.0.UPF) | `b27047229105d47d4621f52b641c21f5de5e57bb5e68c5057f25159277a3f554` |
| [I.pbesol-n-kjpaw_psl.1.0.0.UPF](https://pseudopotentials.quantum-espresso.org/upf_files/I.pbesol-n-kjpaw_psl.1.0.0.UPF) | `f06cf35580c6873c395ad2988f0438d3573267a9cacb3a3f3b90c49f46ba9632` |

The verified runner is the conda-forge Linux x86-64 MPICH build `qe=7.6=mpi_mpich_he3edec4_4`, installed in a user-writable prefix on Ubuntu 24.04 under WSL2. Its [resolved explicit lock](../data/materials/qe76-linux64.lock) includes every package URL and SHA-256. The upstream [QE PW input manual](https://www.quantum-espresso.org/Doc/INPUT_PW.html) documents `nstep=0` as a dry run and `starting_magnetization` as an initial polarization. PBEsol, Hubbard projector and values in the smoke decks exercise syntax only. They are not an attempt to reproduce the method in [S-0024](../sources/S-0024.md) or [S-0026](../sources/S-0026.md).

## Reproduce the setup check

Run from the repository root in Linux, using Python 3.11 or newer and micromamba 2.3.2. The micromamba [package](https://conda.anaconda.org/conda-forge/linux-64/micromamba-2.3.2-0.tar.bz2) used here has SHA-256 `5512233cdd8564a671626081026dc861537a963baa06706baab08fac6f3bb9d2`.

```sh
CONDA_OVERRIDE_CUDA= micromamba create -y -p /tmp/babe-cri3-qe --file data/materials/qe76-linux64.lock
python3 -m analysis.cri3_qe_verify --pw /tmp/babe-cri3-qe/bin/pw.x --pseudos /path/to/UPFs --out /tmp/babe-cri3-smoke
```

The verifier requires a new output directory. It verifies the executable digest, checks both UPF digests, generates and hashes the decks, runs each from its own directory, and preserves stdout, stderr and the initialization report. To generate only the inputs, use `python3 -m analysis.cri3_qe_dry_run --pseudos /path/to/UPFs --out /tmp/babe-cri3-decks`.

On 2026-12-11, all four decks initialized successfully in the lock-recreated prefix. The [run report](../data/materials/qe76-initialization-20261211.json) records the six checks and both log hashes for each job. Matching a future report means the checks and relevant inputs agree, not that wall-time or timestamp-dependent stdout hashes repeat. The original logs emitted an IEEE underflow/denormal note on stderr and still exited normally. This setup check does not establish SCF or magnetic convergence.

A second run that day used a clean checkout of the published research branch and a fresh micromamba package cache. The exact locked solver passed the four initialization checks again.

Two failures affected the handoff. On this WSL host, GPU-probe processes could hang inside the driver before either micromamba or PWSCF proceeded. The command above disables the package manager's CUDA autodetection. The verifier uses one process and an empty UCX plugin directory for the CPU-only setup check. QE also rejected its default fixed occupations for these unrestricted spin seeds. The dry inputs now specify Gaussian smearing without a total magnetization constraint. These workarounds are not settings recommendations for an energy comparison.

## Gate for any later magnetic score

1. Open a formal iteration and commit the prediction and acceptance criteria before any energy comparison. Choose the structural and numerical sensitivity controls before inspection. Document what would count against the expected contrast.
2. Freeze the exact per-job inputs, geometry, binary and dependency lock, pseudopotential hashes, solver settings, restart policy and fresh job directories. Between seeds at one registry allow only the seed and identifiers needed to isolate outputs to change.
3. Keep exit status and unmodified stdout, stderr and hashes for each job. Require a single attributable SCF segment, actual convergence, a finite final converged total energy in Ry and a normal termination. `JOB DONE` alone is not sufficient. Treat stale or appended output, untraceable restarts and dry runs as ineligible. Verify the marker ordering against genuine logs of the pinned solver before finalizing a parser.
4. Require the final site-resolved Cr moments mapped to both layers. An initial parallel or antiparallel seed is not observed final order. Net moment alone cannot distinguish compensation from loss of local magnetic moments. If both seeds converge to the same order, report a state collapse and no paired score.
5. Normalize the paired energy difference `E_AFM − E_FM` per Cr, with both energies in the record. Check numerical sensitivity to the specified cutoff, sampling and other convergence controls. A sign within uncertainty is unresolved. Report method sensitivity separately, especially choices of Hubbard projector and U, interlayer spacing, and spin–orbit treatment.

Do not use the setup check as a label for a holdout or as evidence for an atlas heatmap.

The matched-pair checks prepared for the later SCF stage are documented in [the packet contract](CRI3_PAIRED_PACKET.md). Those tests use synthetic paired outputs, not the dry-run logs.

The [strict, unscored SCF reader](../analysis/cri3_qe_result.py) is tested on artificial 16-site logs and an [excerpt from a real hydrogen SCF](../tests/fixtures/qe76-h16-format.txt) on the pinned QE 7.6 binary. The hydrogen [input](../tests/fixtures/qe76-h16-format.in) used the [PBE hydrogen PAW](https://pseudopotentials.quantum-espresso.org/upf_files/H.pbe-kjpaw_psl.1.0.0.UPF) with SHA-256 `dd48be99c7a91c4163ed123cdac938af189a9f62f382c41e3f664d00a586839d`, the same CPU launch settings as the initialization verifier, and `pw.x -in input.in` in a fresh directory. The raw output hash is `5c317815f93e593a4fc4d793709085ef799de5749a0c58a207b85bfbf95a9950`. The excerpt keeps the parser-relevant lines with trailing whitespace removed. It verifies the real log format only. The hydrogen sites are not a Cr layer assignment and supply no materials score. Full end-to-end parsing and pairing with eligible CrI3 production logs remain a formal pilot gate.

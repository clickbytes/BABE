# Changelog

What changed in what a reader is given, by version. Every entry says which way it cut for the hypothesis: `[for]`, `[against]` or `[neutral]`. A reader is told to weigh the authors' judgement by that ratio, and `python research.py stat` counts it. An entry says what was overturned, not only what was added.

Version numbers: `0.Y.Z`, where `Y` is the iteration and `Z` an erratum to it. Whether the formulation in HYPOTHESIS.md changed is not in the number: a decision record says so, and [VERSIONS.md](VERSIONS.md) shows it. `1.0.0` is reserved for the first formulation with explicit assumptions, its core claims derived, and at least one falsifiable prediction that was not put in by hand. Tooling and rules take no number. A version is in progress until this file has a section for it.

## Unreleased


- [neutral] The repository starts from the research boilerplate: records, one validator, generated views (D-0001). `main` is an index and each iteration is one branch `version/0.Y`; the README is compiled from the records and `VERSIONS.md` lists the released versions.

- [neutral] Prepare the BABE research scope, draft prediction and historical GENESIS audit plan. No scientific result or formulation has been adopted.

- [neutral] The simulation is fixed as one engine with versioned physics plugins, and a scenario cannot change a law (D-0002). The GPU is the main backend and counts only after parity with the reference implementation (D-0003). No scientific result; the formulation is unchanged.

- [neutral] The research is given its order. The author's multi-centre idea is kept outside the formulation as a choice between variants (T-0003), and five proposed questions say in which order its parts can be tested (Q-0002 to Q-0006). Each can end against the idea. No scientific result; the formulation is unchanged.

- [neutral] The stack of the simulator is fixed: a Rust engine, CUDA kernels on NVIDIA hardware, a native window, a Python reference, time in physical units, eight plugin slots with seven active at first (D-0004). The research plan now lists what the model does not contain. No scientific result; the formulation is unchanged.

- [neutral] The proposed formulation now states both parts of the programme: the instrument, and the author's multi-centre idea in the form that keeps the hot early phase of standard cosmology. Ten conjectures are recorded, each with what would end it (C-0001 to C-0010); none has evidence, and the one with no deciding observation (C-0010) is kept outside the formulation. The simulator has a draft specification (docs/ENGINE.md), and the legacy manifest says what a reading of the pasted source shows. The formulation is proposed, not adopted.

- [neutral] The author's idea is recorded as a family of variants rather than one statement, after the author asked for a looser hypothesis built on a primordial field of subatomic matter: the shared premise (C-0011) and the variants on a field with no beginning (C-0012), cycling matter (C-0013), the Big Bang as a local event (C-0014), expansion as local motion (C-0015) and a redshift with another cause (C-0016). Q-0007 asks which of them can state a prediction for the recession of galaxies, the microwave background, the light elements and the early galaxy counts; five stay outside the formulation until it answers. T-0003 is superseded by T-0007, in which the author prunes the family. The shared premise is marked as already known: it is the standard sequence and separates the idea from nothing. The formulation is proposed, not adopted.

- [neutral] The assumption D-0004 rests on is measured and holds: a Rust engine compiles a CUDA plugin when it starts (T-0005). One condition is new, and it is a measurement: the plugin compiles to machine code for the card, because this machine's driver is behind its toolkit and refuses PTX. The figures for one parcel, one step and the largest allocation replace the estimates. No scientific result; the formulation is unchanged.

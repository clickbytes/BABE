# Finding material configurations with unusual behaviour

## Research direction

Use the BABE atlas to look for configurations where composition, structure and conditions together produce behaviour that a simple reference rule misses. A configuration is a specified material in a specified state. Record composition, atomic arrangement, dimensionality, environment and measurement or calculation protocol. Multiple states of one composition are distinct atlas entries.

An unusual case can be a known transition used to calibrate the atlas, a replicated discrepancy with a named model, or a prediction for a configuration without a measurement. Record those evidence classes explicitly. Every discrepancy names its comparator, observable, units, uncertainty and eligible comparison population. Missing data, unresolved signs and observed zeros have distinct fields. For a hypothetical candidate, record evidence for structural feasibility separately from evidence for the predicted property.

The long-term objective is a rule that predicts where a change of behaviour will occur in an unseen configuration, with enough independent checks to tell transferable insight from a local fit. A scalar is useful when it predicts a particular observable in a stated domain. The current [BABE formulation](../HYPOTHESIS.md) remains the statement of the cosmology programme. This materials track is an exploratory use of the atlas.

## First benchmark — bilayer chromium triiodide

Use the same composition and layer count with different stacking arrangements. Published calculations motivate the contrast and published pressure experiments associate a structural change with a change in interlayer magnetic order. Pressure can also change layer separation, so that association is a retrospective reference case. Isolate stacking in a fixed-geometry computational slice before letting separation vary. [Calculation record](../sources/S-0024.md) · [Experimental record](../sources/S-0025.md)

The primary quantity is ΔE = E(antiparallel) − E(parallel), normalized per Cr atom. Positive ΔE favours parallel alignment among those two calculated states. This quantity does not measure remanence, coercivity or the ordering temperature. Keep the two energies, the normalization denominator, numerical uncertainty and other plausible orderings in the record. Use a distinct unresolved class when the numerical uncertainty spans zero or the two-state comparison becomes physically inadequate. The proposed question is [Q-0011](../questions/Q-0011.md).

## Work plan

| Stage | Deliverable and gate |
| --- | --- |
| 1. Reference audit | A source reader checks full text and supplements for the reported registries, geometry, magnetic evidence, conditions and coordinate conventions. A different reviewer confirms the mapping from paper labels to input structures. Pin lawful inputs and checksums. A pressure sweep gives evidence about its own samples and conditions. |
| 2. Reproduce the anchors | Compare the published monoclinic-like and rhombohedral-like registries at fixed layer separation and lattice. Use the same geometry for both spin assignments at each point. Freeze the code, pseudopotentials, functional, magnetic settings and numerical convergence checks. Treat literature signs as targets for retrospective validation. Record failure and suspected sensitivities if signs fail to reproduce. |
| 3. Test a new prediction | If both anchors resolve, map translations within one periodic in-plane cell using an affordable coarse model. An independent evaluator holds back contiguous translation regions and symmetry-related configurations as groups. Freeze the model, sign prediction, abstention rule and metric in the iteration record before high-fidelity labels are opened. Compare a stacking-aware rule against a majority-sign baseline. Report balanced sign accuracy on eligible resolved labels, coverage across the reserved population, and distance to the sign change where the reference resolves it. Report insufficient support when the reserved population cannot test both signs. |
| 4. Challenge the explanation | Test controlled changes in layer spacing and independently converged numerical settings near anchor points and the predicted boundary. Report separately the fixed-distance slice and the relaxed or changed-distance slice. A sign reversal under reasonable numerical settings leaves the affected region unresolved. A different ordering or a loss of local magnetic moments also limits the two-state interpretation. |
| 5. Show the result in the atlas | Use a read-only translation heatmap with periodic coordinates and a selectable layer-spacing slice. Link each point to structures, energies, numerical uncertainty and provenance. Show experiment, calculation, unsupported extrapolation and unresolved sign distinctly. Add a comparison card and exact export using the existing atlas patterns. Keep the atomic and nuclear examples as reference demonstrations. |
| 6. Evaluate transfer | If the rule survives the benchmark and sensitivity checks, select one adjacent material family with independent structural and magnetic references. Freeze a family-held-out split before fitting or tuning. Seek improvement over the same baseline with uncertainty and coverage reported. Rank unmeasured variants only after measuring transfer and recording stability or feasibility evidence separately. |

Use random and uncertainty-based sampling first if computing the entire map is too costly. Compare both against a coarse grid under the same budget using the quality of the inferred sign boundary and coverage. Reinforcement learning becomes a separate experiment only if adapting the sequence demonstrably offers leverage. The [nuclear acquisition protocol](ATLAS_ACQUISITION_PROTOCOL.md) remains a separate question, with reusable machinery for holdouts and audit.

## Review and next action

Run one wave at a time. The orchestrator owns records and integration. The source reader prepares the facts sheet, the computational owner specifies the pilot, an independent evaluator controls reserved labels, and a reviewer checks the atlas against the exported evidence. Give each finding an owner and retest it before closing the wave. Use the [atlas handoff procedure](ATLAS_PLAN.md) and commit predictions separately before formal runs.

Start with the two source records and a verified registry-to-geometry table. That table is the first handoff and determines whether the benchmark can be run on the available hardware or whether a literature-only replay is the appropriate first deliverable. The proposed protocol has no BABE magnetic result yet.

# CrI3 research handoff

Status as of 2026-12-11. The two preparation rounds established a reproducible geometry and a way to reject misleading calculation packets. They did not establish the magnetic preference of either registry in BABE. No production CrI3 SCF energies or reserved labels were produced.

| Area | First round established | Second round established | Still open |
| --- | --- | --- | --- |
| Sources and geometry | The literature motivates a contrast between AB and AB′. The rigid geometries have the same composition, lattice and layer separation, with only the upper layer translated. They are not the published relaxed bilayers. | An input-only software probe verified all 28 proposed decks (two registries × seven numerical rungs × two spin seeds) against the reviewed structure and pinned QE executable, dependency lock and Cr/I pseudopotentials. The probe did not call the solver, produce logs or write a formal freeze. | Choose the formal method and commit its prediction. Do not treat the literature contrast as a BABE result. |
| Solver and evidence | QE initialized all four dry inputs. A separate hydrogen run checked the parser against authentic QE output format, not a CrI3 magnetic state. | Synthetic tests reject swapped logs, inconsistent inputs, reused or constrained states and ineligible numerical comparisons. The comparison uses internal energy, not the tagged smeared free energy. It abstains if the tested uncertainty envelope reaches zero. | A trusted runner must bind each launch and its captured output to the approved input. Then run and review real CrI3 pairs and check convergence. |
| Reserved test | The proposed 6×6 split failed the conditional grouping test when candidate rotations were included. A 9×9 allocation is feasible under the checked grouping, but its two held-out patches support only a descriptive pilot. | No labels were opened and no model was scored. The numerical ladder and model-sensitivity checks remain separate. | Verify solver equivalence, freeze the allocation and prediction, then compare against the majority baseline without reusing development labels. |
| Workflow | The offline materials preview shows both structures on a shared scale, including a shared 3D camera. Missing magnetic evidence is marked explicitly. | New iterations get dependency graphs. Independent review, author decisions and execution are separate gates. The live browser test exercised a recorded update through the real loopback server and CLI. | Keep the graph current as evidence arrives. Preserve prior events and record later corrections separately. |

## Evidence and reproduction

- [Reference audit](CRI3_REFERENCE_AUDIT.md), [geometry preview](materials-preview.html) and [QE setup report](CRI3_QE_DRY_RUN.md) distinguish source evidence, constructed geometry and dry initialization.
- [Packet and ladder guide](CRI3_PAIRED_PACKET.md) specifies how input-only verification and synthetic replay work. A self-consistent packet does not independently prove launch identity or chronology.
- [CrI3 task graph](../build/graph-plans/T-0017.html) and [graph guide](ITERATION_GRAPH.md) show current ownership and review gates.
- A clean checkout of `edc62a4` passed 249 unit tests and the release self-test. Its [GitHub CI run](https://github.com/clickbytes/BABE/actions/runs/48697232821) passed on Windows and Linux, including the offline and live graph check in Edge. These verify tooling, not material behavior.

```sh
python build.py --check
python build.py --test
python -m unittest tests.test_cri3_pair_packet tests.test_cri3_ladder
python tools/iteration_plan.py plans/T-0017.json status
node tests/iteration_plan_browser.mjs
```

## Next decision and next work

Proceed independently with the launch-provenance fixture described in the [packet guide](CRI3_PAIRED_PACKET.md). Test fresh scratch directories, input changes before launch, nonzero exits and a log copied from another job. This does not require opening the science iteration.

The author still owns the [version-base decision](../tasks/T-0018.md). Formal commissioning waits for that decision, a separately committed prediction and the reviewed launch-provenance gate. If the real pairs converge to the same magnetic order or the numerical margin is insufficient, record that outcome without assigning a preference. No result here changes the BABE hypothesis.

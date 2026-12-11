# Bilayer CrI3 reference audit for Q-0011

Status is in progress. This audit supports [T-0017](../tasks/T-0017.md). The reported labels below belong to the cited authors and do not constitute a fresh BABE calculation or a held-out result.

| Packet | Owner | Review required |
| --- | --- | --- |
| Magnetic evidence and methods | `reference_cri3` | Verify each locator, evidence category and sample conditions |
| Registry-to-geometry mapping | `geometry_cri3` | Verify the physical meaning of each basis and shift and whether coordinates can be pinned |
| Compute feasibility | `compute_cri3` | Verify executable availability, inputs and the cheapest honest pilot |

## Early verified distinction

The pressure paper's preprint distinguishes the optical magnetic signal measured in the bilayer region from polarized Raman measurements concentrated on the five-layer region. Its Fig. 3 and the corresponding text therefore support structural interpretation in their stated sample regions. They do not give a registry measurement on the same bilayer region used for its magnetic trace. Keep the two rows separate when preparing a reference table. [Pressure paper, text and figures](https://arxiv.org/pdf/1905.10905)

The stacking calculation reports exchange parameters and energy comparisons. Their units and sign conventions belong to different quantities. Keep exchange parameters separate from the proposed BABE difference of paired total energies per Cr atom. An exchange parameter in meV per squared Bohr magneton cannot be copied as an energy per Cr atom. [Stacking calculation preprint](https://arxiv.org/html/1808.06559)

The same calculation reports that the AB′ sign changes under a different Hubbard U. Label this anchor sensitivity-critical. Its Fig. 2 maps include interpolation over a coarse grid supplied by the calculation. Map pixels and symmetry copies cannot serve as independent held-out labels. Use computed grid coordinates with a source locator if the underlying values are recoverable. [Stacking calculation, Fig. 2 and its discussion](https://arxiv.org/html/1808.06559)

## Admission rule for the first geometry table

For each anchor, name the source and locator, in-plane basis and origin, layer orientation, upper-relative-to-lower displacement, the definition of separation, and the coordinate bytes or construction recipe. A structural analogy or schematic is a reference for interpretation. An executable pair additionally needs both spin initializations on identical coordinates and explicit versioned calculation settings. Never mix fractional shifts from different bases before establishing the transformation.

## Registry crosswalk

| Anchor | Wang et al. construction convention | Sivadas et al. Fig. 2 convention |
| --- | --- | --- |
| AB, rhombohedral-like | Upper relative to lower from the unshifted configuration, `(-1/3, +1/3)` or `(2/3, 1/3)` modulo the in-plane lattice | Reference registry, no shift |
| AB′, monoclinic-like | Upper relative to lower from the unshifted configuration, `(1/3, 0)` | Bottom layer shift `(1/3, 0)` relative to AB |

These are author-local conventions. Matching a label does not equate the tuples, because the reference geometry, moving layer and basis can differ. The first implementation should use a single source convention end to end and verify the resulting local Cr registry against a source figure before generating inputs. Preserve the actual basis vectors alongside any fractional pair. Refer to the bulk crystal phases by analogy when naming constructed bilayers, since the bulk diffraction geometry has its own layer count, lattice and temperature. [Wang et al., structural properties](../sources/S-0026.md) · [Sivadas et al.](../sources/S-0024.md) · [McGuire et al.](../sources/S-0027.md)

The Sivadas supplement lists cell metrics and distinct relaxed separations for AB and AB′. A common fixed-distance calculation would be a controlled comparison, separate from a reproduction at those author-specific relaxed geometries. Do not silently substitute one for the other. The geometry review found no standalone machine-readable bilayer coordinates in the two original anchors. The monolayer coordinate search remains open.

## Retrospective anchors and feasibility

| Reference | What was inspected | Relation to the proposed test |
| --- | --- | --- |
| Sivadas et al., Figs. 1–3 | AB prefers parallel alignment in the reported calculation. At U = 3 eV, AB′ weakly prefers antiparallel alignment. The text around Fig. 2 reports a switch to parallel at U = 2 eV. | Qualitative calibration targets. Figure 2 reports E(FM) − E(AFM) in meV per bilayer cell, positive for antiparallel. BABE uses E(AFM) − E(FM) per Cr. An admissible conversion reverses the sign and divides by the documented number of Cr atoms in the calculated cell. This is separate from the model exchange parameter in meV per squared Bohr magneton. |
| Li et al., Fig. 2 | Optical magnetic response in two-layer and five-layer regions under the treatment and in the control condition. | Physical reference for a response to pressure history. It combines changes in stacking, spacing and sample history. |
| Li et al., Fig. 3 | Polarization-dependent Raman evidence in the five-layer region. | A separate structural observation, with no direct bilayer registry label derived from this figure. |

The local executable audit found no plane-wave DFT executable among the common installations checked on PATH and no local staged CrI3 geometry or pseudopotential. NumPy and SciPy are available. Runtime access to Docker and WSL was not established. The feasible current route is a literature-reference replay and preparation of validated geometry inputs. A future paired calculation needs an available solver and pinned pseudopotentials, with periodic-image, cutoff, sampling and spin-state consistency checks before interpreting an energy sign.

The authors' published reference maps may guide calibration, including the choice of promising areas. A held-out result requires a prediction fixed before a fresh paired calculation for an unused exact geometry or before opening an independent reference that did not inform development. Reproduced figure labels, interpolated pixels and symmetry copies belong in the reference layer.

Run `python analysis/cri3_replay.py` to print the versioned [anchor record](../data/materials/cri3_anchors.json), its two source frames and the sign conversion. The replay validates the record and uses no DFT engine.

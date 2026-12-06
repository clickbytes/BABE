# Historical GENESIS material — import pending

GENESIS is exploratory software preceding BABE, not a verified reference implementation. The prior reports describe a dimensionless local-cloud model, 44 modeled species, a weighted-population reaction network, effective hydrodynamics and stellar evolution, checkpoints and a separate RenderFrame visualization contract. The following locally available artifacts were SHA-256 checked on 2026-12-06; they are not yet stored in this repository.

| Artifact | SHA-256 |
| --- | --- |
| GENESIS_v1.7_Visual.html | 7cad80bde6d4bb1dc0ef029bc4c94c6070c99755900ee65c4c061d8bbf474cab |
| GENESIS_v1.7_Visual_source.zip | 091efa74405944d6af9daa7732990abe526af4e6a898747ef9780afbae01631b |
| GENESIS_seed12_step1400.json | 2062152ce46effada3966d43fab49a826988a44646a72432cedf0e279df5422e |
| GENESIS_v1.0_test_report.txt | 959eec4a47a0485f644307c2b4f825fc272cb319f1135327183daa3ae1f4f6a9 |

Historical conversation reports (not reproduced here): the seed 12 run reached 1400 iterations after checkpoint migration, 493 model supernovae, and approximately 18.83% of initial baryonic mass in recycled gas; a later audit reported 99.4% of stellar mass within one gravitational softening radius. These are model outputs, not astrophysical observations. Natural second-generation ignition, planetary formation, complete mechanical energy balance and hardware GPU validation remain unverified. The central unresolved concentration is a priority diagnostic, not a galaxy.

T-0002 tracks importing the source and checkpoint and verifying commands, configurations, versions and denominators before any claims are given computed or reproduced status. Preserve negative results.

## A reading of the source pasted on 2026-12-06

The author pasted one HTML source into conversation. It was read whole, not run and not checksummed. Its header names "v1.1–1.6 Visual Engine" and this manifest names v1.7, so whether it is the file listed above is unknown. Everything below is a reading, not a reproduced result.

What the program is: one HTML file with a JavaScript engine, 360 parcels at the start, 22 species and their antimatter, model units with no mapping to physical time. It starts as a hot ball of quarks and antiquarks in empty space.

Kept in the new design ([docs/ENGINE.md](../../../docs/ENGINE.md)):

- the ledger of baryon number, charge and lepton number, exact by the way each reaction is written;
- nuclear masses taken from published tables, which make the energies of nuclear reactions real;
- the log of events with what led to each;
- saving and loading of state with the random seed, an audit, and conversion of older checkpoints;
- the view kept apart from the physics, and a mode with no drawing;
- splitting and merging of parcels with the composition conserved;
- the layout of the interface.

Replaced:

| In the legacy source | The limit | In the new design |
| --- | --- | --- |
| model units | no seconds, no years | physical units |
| reaction rates as smooth switches in temperature | invented, not measured | rates from published tables, as plugins |
| the neutron share set at the start | the amount of helium follows from a number set by hand | it has to come out of the calculation |
| the share of antimatter set at the start | set by hand | a stated parameter of the scenario |
| one time step for all parcels, first order | one fast parcel slows all | a step per parcel |
| one smoothing length for every parcel | the gas cannot resolve what is smaller | a size set by density |
| energy ledger without motion and gravity | partial | full |
| a supernova shell that adds heat only | it can stop star formation and cannot start it | a shock that carries momentum |
| a black hole as a label on a point mass | it does not grow | accretion |
| two quark species with an invented mass | not a model of quarks | the last plugin |
| the GPU for gravity only, 32-bit, copied back every step | little gain | the whole step on the GPU |
| laws and scenario in one place in the code | a number set by hand is not visible as one | engine, plugins and scenario files |

Two consequences for the questions are recorded where they belong: the single centre of the reports is what this set-up would be expected to give (Q-0002), and its supernova could only suppress star formation (Q-0003).

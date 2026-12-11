# Element and isotope atlas

The [materials work plan](../docs/MATERIALS_PLAN.md) describes the proposed magnetic benchmark. The separate [offline materials preview](../docs/materials-preview.html) compares two constructed CrI3 registries in top and side views or with a shared adjustable 3D camera. It contains geometry and source notes, with no magnetic scores. Run `python -m atlas.materials_preview` to recreate it, and `node tests/materials_preview_browser.mjs` to exercise it in Edge on Windows (or set `BABE_CHROMIUM` to a Chromium executable).

Open [the two-example preview](../docs/atlas-preview.html) from a local checkout to try the sulfur and deuteron cases without downloading the reference tables. Run `python -m atlas preview` to recreate it from the tracked worked examples. Run `python -m atlas preview --check` to verify it.

From the repository root, run:

```sh
python -m atlas fetch
python -m atlas serve
```

Open the address printed by the server. Start with sulfur or choose another target in the guided comparison. Lock your own forecast before revealing the ionization energy, then compare it with the step taken from the previous period and the same-period predecessor. Switch to nuclei and select deuterium to compare AME2020 with both liquid-drop fits.

Search an element by name, symbol or atomic number. To jump directly to an isotope, use a name such as `Ca-40`, `40Ca` or `Calcium 40`. Enter selects a unique match and Escape clears the filter.

Try these comparisons:

1. In the guided atomic exercise, compare sulfur's two forecasts before revealing the reference. After reveal, compare the point with the paired period-wide table.
2. Search for `Ca-40`, switch the map to **Reference minus model**, and turn on the shell guides. Compare the selected isotope's signed residual in the object card with the difference of cohort means in the shell table.
3. Open deuterium and change the nuclear unit from total MeV to MeV per nucleon. The plot and chain use the chosen unit. The object comparison, shell contrasts and fit-error summaries keep their explicitly labelled total energies.

The nuclear residual display compares the selected nucleus with experimentally based rows in the same mass range. It reports the source uncertainty and the cohort's typical model discrepancy separately. The proton–neutron map marks the boundary of the C-0031 fit at mass number 16. Turn on the shell guides to see the neutron and proton counts examined in that record. The contrast table compares the mean residual at each count with the mean two to four nucleons away, with both group sizes shown. Switch nuclear plots between total MeV and MeV per nucleon while keeping the same selection. The contrast table uses total MeV throughout.

Open the selected isotope's chain to plot the same quantity against neutron count for one element. Markers distinguish evaluations from estimates. A table lists exact values and unavailable points. The chart keeps the source points discrete.

For nuclei below mass number 60, the residual panel also compares the two fits on the same measured light-nucleus subset. It gives the number of cases and identifies which fit included them. The comparison shows how the existing formula extrapolates when trained on heavier nuclei.

`python -m atlas export` writes `dist/atlas.html` for local offline use. The exported HTML embeds the local reference tables. Follow the source terms before sharing it. Use the experiment panel to download a session, and use the same data version to reopen it. The local service can also save a session under `data/atlas/runs/` and reopen it by its run ID. Serving or exporting keeps a fingerprinted local copy of that data version under `external/atlas/versions/`. Run `python -m atlas replay SESSION.json` to verify the comparison against that retained version from the command line.

Use the optional research notes to record the comparison cohort, the threshold for an interesting deviation and an observation that would overturn the interpretation. These travel with the session. A formal research record follows the repository's separate iteration procedure.

Use **Download comparison CSV** to save exact numbers for the selected period, group or isotope chain. Each row gives the dataset fingerprint, unit and source status. The guided exercise leaves unrevealed values and forecasts that use them blank until you reveal the target. It uses published data, and the standalone HTML contains the underlying source values.

The [input manifest](../data/inputs.tsv) pins the three upstream files. [Source notes](../docs/ATLAS_FACTS.md) describe their coverage and status flags.

Run `python -m atlas coverage` to print the number of records by source status and the checksums used. The atomic cards pair NIST ionization values with the PubChem catalogue's electron configurations, including the catalogue's prediction marker where present.

To open a session against an older retained snapshot in the interface, start the service with `python -m atlas serve --dataset SHA256` using the session's `dataset` field. The same option works for offline export.

Run `python -m atlas.examples` to regenerate the [worked example record](../data/atlas/worked-examples.json), and `python -m atlas.figure` to regenerate the README figure from the same verified inputs.
Run `python -m atlas check` to verify both tracked artifacts against the inputs without rewriting them.

The optional acquisition benchmark requires Python 3.12 or newer and NumPy from the `atlas-benchmark` dependency group. In that Python environment run `python -m pip install "numpy==2.5.4"` or install the group with your dependency manager. Run `python -m atlas.acquisition prepare` to validate and export the partition and starting coordinates. This step emits no hidden targets and does not compare policies. The [research protocol](../docs/ATLAS_ACQUISITION_PROTOCOL.md) defines when to run the formal comparison.

Run `python -m atlas.acquisition demo` to generate `dist/atlas-acquisition-demo.json` with artificial energies. Load it in the atlas report panel to try the error-versus-budget plot and exact tables. The viewer labels this report as synthetic. The training command rejects it as input to a formal run.

After exporting, run `node tests/atlas_ui_smoke.mjs dist/atlas.html` to check the real embedded data and exercise the forecast, replay and nuclear plots in an offline DOM harness. Pass `dist/atlas-acquisition-demo.json` as a second argument to check the report viewer. Add `docs/atlas-preview.html` as a third argument to check the offline preview too. The repository test command checks parsers, model inputs and session validation.

With the pinned inputs and Node installed, run `python -m tests.atlas_http_smoke` to drive the same client through save and reopen against a temporary loopback server. The check also parses the generated CSV files with Python and compares the values and source hashes with the loaded snapshot. Test files stay in a disposable directory.

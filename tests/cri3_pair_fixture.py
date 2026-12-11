"""Synthetic SCF packet for matched-pair tests. It never invokes a solver."""

import hashlib
import json
from decimal import Decimal

from analysis.cri3_geometry import DEFAULT_MONOLAYER, _read_json, build_manifest
from analysis.cri3_qe_dry_run import PSEUDOPOTENTIALS, _deck_text
from analysis.cri3_replay import DEFAULT, load_reference
from tests.test_cri3_qe_result import fake_log


def artifact(base, path, text):
    p = base / path
    p.parent.mkdir(parents=True, exist_ok=True)
    data = text.encode("utf-8") if isinstance(text, str) else text
    p.write_bytes(data)
    return {"path": path, "sha256": hashlib.sha256(data).hexdigest()}


def synthetic_packet(base, *, anchor_id="AB", rung=None, spacing=6.7, vacuum=18,
                     internal_delta="0.00010000", tagged_delta="-0.01000000", edits=()):
    manifest = build_manifest(load_reference(DEFAULT), _read_json(DEFAULT_MONOLAYER, "monolayer"), spacing, vacuum)
    anchor = next(row for row in manifest["anchors"] if row["id"] == anchor_id)
    geometry = artifact(base, "shared/geometry.json", json.dumps(manifest))
    states = {}
    for state in ("parallel", "antiparallel"):
        job = f"jobs/{state}"
        is_afm = state == "antiparallel"
        deck = _deck_text(anchor, state, f"fixture_{rung}_{state}" if rung else f"fixture_{state}")
        deck = deck.replace("nstep = 0", "nstep = 1").replace("'../pseudo'", "'../../shared/pseudo'")
        for before, after in edits:
            if before not in deck:
                raise ValueError(f"fixture edit source not found: {before}")
            deck = deck.replace(before, after, 1)
        sign = -1 if is_afm else 1
        moment = (sign * Decimal("2.5"), sign * Decimal("2.4"))
        output = fake_log(moment)
        if is_afm:
            output = output.replace("-1372.80360246", f"{Decimal('-1372.80360246') + Decimal(internal_delta):.8f}")
            output = output.replace("-1372.81905599", f"{Decimal('-1372.81905599') + Decimal(tagged_delta):.8f}")
        if rung:
            output = output.replace("v.7.6 starts", f"v.7.6 starts (synthetic fixture {rung})", 1)
        states[state] = {
            "job_dir": job,
            "input": artifact(base, f"{job}/input.in", deck),
            "stdout": artifact(base, f"{job}/stdout.txt", output),
            "stderr": artifact(base, f"{job}/stderr.txt", ""),
            "exit_code": 0,
            "started_utc": "2026-01-01T00:00:00Z",
            "finished_utc": "2026-01-01T00:01:00Z",
            "seed": {"Cr1": "0.3", "Cr2": "-0.3" if is_afm else "0.3", "I": "0"},
        }
    return {
        "schema": "babe-cri3-paired-scf/1",
        "pair_id": "synthetic-" + anchor_id + (f"-{rung}" if rung else ""),
        "anchor_id": anchor_id,
        "geometry": geometry,
        "shared": {
            "executable": {**artifact(base, "shared/bin/pw.x", "Not an executable. Fixture bytes."), "version": "7.6"},
            "lock": artifact(base, "shared/qe.lock", "Fixture lock. No dependency resolution."),
            "pseudopotentials": [
                {"label": element, "filename": pp["filename"],
                 **artifact(base, f"shared/pseudo/{pp['filename']}", "Fixture pseudo bytes: " + element)}
                for element, pp in PSEUDOPOTENTIALS.items()
            ],
        },
        "parser": {"name": "analysis.cri3_qe_result.parse_scf", "version": "7.6"},
        "target": {"energy": "internal_energy_ry", "delta": "E_AFM-E_FM",
                   "normalization": {"unit": "meV/Cr", "cr_count": 4, "ry_to_mev": "13605.693122990",
                                     "source": "CODATA 2022"}},
        "runs": states,
    }

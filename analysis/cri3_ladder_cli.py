"""Inspect input-only packets, freeze a numerical ladder, or replay captured logs."""

import argparse
from dataclasses import asdict, replace
from decimal import Decimal
import json
from pathlib import Path
import sys

from analysis.cri3_ladder import (
    FrozenLadder, FrozenRung, LadderError, _validate_frozen, freeze_ladder,
    replay_ladder, reviewed_anchor_sha256, reviewed_toolchain_sha256,
)
from analysis.cri3_pair_packet import _contained_path, attest_pair, attest_pair_inputs

DESIGN = "babe-cri3-ladder-design/1"
FREEZE = "babe-cri3-ladder-freeze/1"
OUTCOMES = "babe-cri3-ladder-outcomes/1"


def _read(path):
    def unique(pairs):
        answer = {}
        for key, value in pairs:
            if key in answer:
                raise LadderError(f"{path}: duplicated field {key}")
            answer[key] = value
        return answer

    data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)
    if not isinstance(data, dict):
        raise LadderError(f"{path}: expected an object")
    return data


def _template(data, schema, fields):
    if data.get("schema") != schema or set(data) != {"schema", *fields}:
        raise LadderError(f"{schema}: expected fields " + ", ".join(sorted(fields)))


def _decimal(value):
    if not isinstance(value, str):
        raise LadderError("store exact decimal values as strings")
    return Decimal(value)


def _packets(index, fields, schema):
    data = _read(index)
    _template(data, schema, {*fields, "rungs"})
    items = data["rungs"]
    if not isinstance(items, list):
        raise LadderError("rungs must be an ordered array")
    roles = set()
    paths = []
    for row in items:
        expected = {"rung", "packet", "numerics"} if schema == DESIGN else {"rung", "packet"}
        if not isinstance(row, dict) or set(row) != expected or not isinstance(row["rung"], str):
            raise LadderError("each rung needs a name and a relative packet path")
        role = row["rung"]
        if role in roles:
            raise LadderError(f"duplicate rung {role}")
        roles.add(role)
        path = _contained_path(index.resolve().parent, row["packet"], f"{role} packet",
                               must_exist=schema != OUTCOMES)
        paths.append((role, path))
    return data, paths


def encode_freeze(plan):
    _validate_frozen(plan)
    return {"schema": FREEZE, **asdict(plan)}


def decode_freeze(raw):
    _template(raw, FREEZE, {"anchor_id", "spacing_angstrom", "structure_sha256", "model_sha256",
                            "toolchain_sha256", "rungs", "floor_mev_per_cr", "min_abs_cr_moment"})
    items = raw["rungs"]
    fields = {"rung", "pair_id", "geometry_sha256", "input_sha256", "numerics"}
    if not isinstance(items, list) or any(not isinstance(item, dict) or set(item) != fields for item in items):
        raise LadderError("frozen rung objects must contain exactly " + ", ".join(sorted(fields)))
    plan = FrozenLadder(
        raw["anchor_id"], _decimal(raw["spacing_angstrom"]), raw["structure_sha256"],
        raw["model_sha256"], tuple(tuple(entry) for entry in raw["toolchain_sha256"]),
        tuple(FrozenRung(item["rung"], item["pair_id"], item["geometry_sha256"],
                         tuple(item["input_sha256"]), tuple(tuple(field) for field in item["numerics"]))
              for item in items),
        _decimal(raw["floor_mev_per_cr"]), _decimal(raw["min_abs_cr_moment"]),
    )
    _validate_frozen(plan)
    return plan


def _dump(data):
    return json.dumps(data, default=str, sort_keys=True, indent=2) + "\n"


def _write_new(path, data):
    with path.open("x", encoding="utf-8", newline="\n") as f:
        f.write(_dump(data))


def _inspect(path):
    inputs = attest_pair_inputs(_read(path), path.resolve().parent)
    return {name: getattr(inputs, name) for name in (
        "pair_id", "anchor_id", "spacing_angstrom", "structure_sha256", "model_sha256"
    )} | {"artifacts": dict(inputs.artifact_sha256_by_role), "numerics": dict(inputs.numerics)}


def freeze_from_design(index):
    fields = {"anchor_id", "spacing_angstrom", "reviewed_model_sha256", "floor_mev_per_cr", "min_abs_cr_moment"}
    design, packets = _packets(index, fields, DESIGN)
    anchor = design["anchor_id"]
    spacing = _decimal(design["spacing_angstrom"])
    inputs = [(rung, attest_pair_inputs(_read(path), path.parent)) for rung, path in packets]
    return freeze_ladder(
        inputs, anchor_id=anchor, spacing_angstrom=spacing,
        expected_structure_sha256=reviewed_anchor_sha256(anchor, spacing),
        reviewed_model_sha256=design["reviewed_model_sha256"],
        expected_toolchain_sha256=reviewed_toolchain_sha256(),
        expected_numerics={entry["rung"]: entry["numerics"] for entry in design["rungs"]},
        floor_mev_per_cr=_decimal(design["floor_mev_per_cr"]),
        min_abs_cr_moment=_decimal(design["min_abs_cr_moment"]),
    )


def replay_from_index(frozen, outputs):
    _, packets = _packets(outputs, set(), OUTCOMES)
    observed, rejected = {}, []
    for rung, path in packets:
        try:
            observed[rung] = attest_pair(_read(path), path.parent, min_abs_cr_moment=frozen.min_abs_cr_moment)
        except (OSError, ValueError) as exc:
            rejected.append(f"{rung}: {exc}")
    result = replay_ladder(frozen, observed)
    if rejected:
        # A bad extra packet must not disappear as an omitted observation.
        result = replace(result, status="incomplete", sign=None,
                         reasons=(*result.reasons, *rejected), tested_envelope_mev_per_cr=None)
    return result


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    subs = cli.add_subparsers(dest="command", required=True)
    inspect = subs.add_parser("inspect", help="read a pair's inputs only for method review")
    inspect.add_argument("packet", type=Path)
    freeze = subs.add_parser("freeze", help="write new frozen input bindings")
    freeze.add_argument("design", type=Path)
    freeze.add_argument("output", type=Path)
    replay = subs.add_parser("replay", help="evaluate captured results without launching a solver")
    replay.add_argument("freeze", type=Path)
    replay.add_argument("outcomes", type=Path)
    args = cli.parse_args(argv)
    try:
        if args.command == "inspect":
            print(_dump(_inspect(args.packet)), end="")
        elif args.command == "freeze":
            _write_new(args.output, encode_freeze(freeze_from_design(args.design)))
            print(args.output)
        else:
            result = replay_from_index(decode_freeze(_read(args.freeze)), args.outcomes)
            print(_dump(asdict(result)), end="")
    except (OSError, TypeError, KeyError, ArithmeticError, ValueError) as exc:
        cli.exit(1, f"ladder: {exc}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())

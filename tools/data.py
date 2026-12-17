"""Offline schema inspection, capture comparison, and declared-type validation."""

from __future__ import annotations

import argparse
import json

from .common import changes, lan, read_records, schema_by_id, snapshot


def validate(dps):
    schema = schema_by_id()
    issues = []
    for dp, value in dps.items():
        if dp not in schema:
            issues.append({"dp": dp, "issue": "not_in_captured_schema"})
            continue
        prop = schema[dp].get("property", {})
        kind = prop.get("type")
        valid = {
            "bool": type(value) is bool,
            "value": type(value) is int,
            "bitmap": type(value) is int and value >= 0,
            "enum": isinstance(value, str),
            "string": isinstance(value, str),
            "raw": isinstance(value, str),
        }.get(kind)
        if valid is False:
            issues.append(
                {"dp": dp, "issue": "declared_type_mismatch", "declared_type": kind}
            )
            continue
        if kind == "value":
            if any(
                bound in prop
                and (value < prop[bound] if bound == "min" else value > prop[bound])
                for bound in ("min", "max")
            ):
                issues.append({"dp": dp, "issue": "outside_declared_range"})
            if prop.get("step", 0) > 0 and (value - prop.get("min", 0)) % prop["step"]:
                issues.append({"dp": dp, "issue": "outside_declared_step"})
        elif kind == "enum" and "range" in prop and value not in prop["range"]:
            issues.append({"dp": dp, "issue": "outside_declared_enum"})
        elif kind == "string" and len(value) > prop.get("maxlen", len(value)):
            issues.append({"dp": dp, "issue": "outside_declared_length"})
    return issues


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="action", required=True)
    schema = sub.add_parser(
        "schema", help="Print declared metadata; no device connection"
    )
    schema.add_argument("--dp")
    diff = sub.add_parser(
        "diff", help="Compare final reconstructed states of two captures"
    )
    diff.add_argument("before")
    diff.add_argument("after")
    check = sub.add_parser("validate", help="Check a capture against declared schema")
    check.add_argument("capture")
    timeline = sub.add_parser(
        "timeline", help="List one non-private DP's captured transitions"
    )
    timeline.add_argument("capture")
    timeline.add_argument("--dp", required=True)
    return p


def main():
    args = parser().parse_args()
    if args.action == "schema":
        data = schema_by_id()
        if args.dp:
            if args.dp not in data:
                raise SystemExit("DP not in captured schema")
            data = data[args.dp]
    elif args.action == "diff":
        data = changes(snapshot(args.before), snapshot(args.after))
    elif args.action == "validate":
        state = snapshot(args.capture)
        schema = schema_by_id()
        data = {
            "issues": validate(state),
            "present_ids": sorted(state, key=int),
            "missing_non_private_ids": sorted(
                schema.keys() - state.keys() - lan.PRIVATE_DPS, key=int
            ),
            "note": "Schema declarations are not firmware behavior guarantees; missing DPs are not necessarily errors.",
        }
    else:
        if args.dp in lan.PRIVATE_DPS:
            raise SystemExit("Identity/location DP excluded")
        data = []
        for record in read_records(args.capture):
            points = record.get("changes", record.get("dps", {}))
            if args.dp in points:
                data.append(
                    {
                        "time": record.get("time"),
                        "kind": record.get("kind"),
                        "value_or_change": points[args.dp],
                    }
                )
    print(json.dumps(data, ensure_ascii=False, indent=2))
    return 1 if args.action == "validate" and data["issues"] else 0


if __name__ == "__main__":
    raise SystemExit(main())

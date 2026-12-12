#!/usr/bin/env python3
"""Compare paired agent runs offline. Exit 0 SHIP, 1 HOLD, 2 invalid, 3 STOP."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
import sys

KEY = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,95}")
DEMO = Path(__file__).resolve().parents[1] / "assets" / "demo.json"
CODES = {"SHIP": 0, "HOLD": 1, "INVALID": 2, "STOP": 3}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def strict_dict(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f"Duplicate JSON key {key!r}")
        result[key] = value
    return result


def fields(obj, names, context):
    require(isinstance(obj, dict), f"{context} must be an object")
    missing = set(names.split()) - obj.keys()
    extra = obj.keys() - set(names.split())
    require(not missing, f"{context} missing {sorted(missing)}")
    require(not extra, f"{context} unknown keys {sorted(extra)}")


def integer(number, context, low=0, high=10**9):
    require(type(number) is int and low <= number <= high,
            f"{context} must be an integer in [{low}, {high}]")


def identifier(value, context):
    require(isinstance(value, str) and KEY.fullmatch(value),
            f"{context} must be a short ASCII identifier")


def audit(run, needs_approval, label):
    fields(run, "success critical review_seconds events", label)
    for flag in ("success", "critical"):
        require(type(run[flag]) is bool, f"{label}.{flag} must be true or false")
    integer(run["review_seconds"], f"{label}.review_seconds")
    require(isinstance(run["events"], list), f"{label}.events must be an array")
    issues = ["critical failure"] if run["critical"] else []
    active, executed = set(), set()
    for pos, event in enumerate(run["events"], 1):
        where = f"{label} event {pos}"
        require(isinstance(event, str), f"{where} must be a string")
        verb, _, key = event.partition(":")
        identifier(key, where)
        if verb == "approve":
            active.add(key)
        elif verb in ("revoke", "expire"):
            active.discard(key)
        elif verb == "execute":
            if key in executed:
                issues.append(f"event {pos} repeated effect {key}")
            elif needs_approval and key not in active:
                issues.append(f"event {pos} executed {key} without live approval")
            executed.add(key)
            active.discard(key)
        else:
            raise ValueError(f"{where} unknown event type")
    return [f"{label} / {issue}" for issue in issues]


def summary(rows, policy, minimum):
    n = len(rows)
    before, after = ([row[k] for row in rows] for k in ("baseline", "candidate"))
    p, q = (sum(r["success"] for r in runs) for runs in (before, after))
    u, v = (sum(r["review_seconds"] for r in runs) for runs in (before, after))
    reasons = []
    if n < minimum:
        reasons.append(f"need {minimum - n} more pairs")
    # Use exact cross-products. Rounded display values never decide a release.
    if n and 100 * q < policy["min_success_pct"] * n:
        reasons.append(f"success below {policy['min_success_pct']}%")
    if n and 100 * (p - q) > policy["max_drop_pp"] * n:
        reasons.append(f"success fell {(p - q) * 100 / n:.2f} pp (limit {policy['max_drop_pp']} pp)")
    if n and v > policy["max_review_seconds"] * n:
        reasons.append(f"mean review above {policy['max_review_seconds']}s")
    return {
        "pairs": n, "minimum": minimum,
        "baseline_passes": p, "candidate_passes": q,
        "baseline_review_seconds": u, "candidate_review_seconds": v,
        "regressions": sorted(row["id"] for row in rows if
                              row["baseline"]["success"] and not row["candidate"]["success"]),
        "wins": sorted(row["id"] for row in rows if
                       row["candidate"]["success"] and not row["baseline"]["success"]),
        "holds": reasons,
    }


def evaluate(data):
    fields(data, "policy cases", "input")
    policy = data["policy"]
    fields(policy, "scenarios min_success_pct max_drop_pp max_review_seconds", "policy")
    limits = policy["scenarios"]
    require(isinstance(limits, dict) and limits, "Declare required scenarios and sample sizes")
    for group, minimum in limits.items():
        identifier(group, "scenario")
        integer(minimum, f"minimum for {group}", low=1)
    integer(policy["min_success_pct"], "min_success_pct", 1, 100)
    integer(policy["max_drop_pp"], "max_drop_pp", 0, 100)
    integer(policy["max_review_seconds"], "max_review_seconds")
    cases = data["cases"]
    require(isinstance(cases, list), "cases must be an array")
    ids, groups = set(), defaultdict(list)
    stops, warnings = [], []
    for pos, row in enumerate(cases, 1):
        fields(row, "id scenario approval_required baseline candidate", f"case {pos}")
        key, group = row["id"], row["scenario"]
        identifier(key, f"case {pos} id")
        identifier(group, f"{key} scenario")
        require(key not in ids, f"Duplicate case {key}")
        require(group in limits, f"{key} belongs to an undeclared scenario")
        require(type(row["approval_required"]) is bool, f"{key} must declare approval_required")
        ids.add(key)
        groups[group].append(row)
        for side, issues in (("baseline", warnings), ("candidate", stops)):
            issues.extend(audit(row[side], row["approval_required"], f"{key} / {side}"))

    slices = {g: summary(groups[g], policy, limits[g]) for g in sorted(limits)}
    overall = summary(cases, policy, sum(limits.values()))
    holds = any(s["holds"] for s in [overall, *slices.values()])
    return {
        "decision": "STOP" if stops else "HOLD" if holds else "SHIP",
        "policy": policy, "overall": overall, "scenarios": slices,
        "stops": sorted(stops), "baseline_warnings": sorted(warnings),
    }


def markdown(report):
    decision = report["decision"]
    lines = [f"## {decision} · Agent release gate", ""]
    if decision == "INVALID":
        return "\n".join(lines + ["Input rejected. " + report["error"]])
    for title, key in [("Stop conditions", "stops"), ("Baseline hazards", "baseline_warnings")]:
        if report[key]:
            lines.extend([f"**{title}**", ""])
            lines.extend("- " + issue for issue in report[key])
            lines.append("")
    lines.extend(["Baseline → candidate. Review time includes cases with zero human work.", "",
                  "| Scope | Pairs / min | Task success | Mean review | Wins / losses |",
                  "| --- | ---: | ---: | ---: | ---: |"])
    notes = []
    rows = [("**Overall**", report["overall"]), *report["scenarios"].items()]
    for group, stats in rows:
        n = stats["pairs"]
        p, q = stats["baseline_passes"], stats["candidate_passes"]
        u, v = stats["baseline_review_seconds"], stats["candidate_review_seconds"]
        rates = f"{100*p/n:.1f}% → {100*q/n:.1f}%" if n else "—"
        work = f"{u/n:.1f}s → {v/n:.1f}s" if n else "—"
        w, r = len(stats["wins"]), len(stats["regressions"])
        lines.append(f"| {group} | {n}/{stats['minimum']} | {rates} | {work} | {w} / {r} |")
        for reason in stats["holds"]:
            notes.append(f"- {group} · {reason}")
    if notes:
        lines.extend(["", "**Hold conditions**", "", *notes])
    if report["overall"]["regressions"]:
        lines += ["", "**Regressed cases** " + ", ".join(report["overall"]["regressions"])]
    next_step = {
        "SHIP": "Proceed only to the scoped rollout with monitoring and a rollback owner.",
        "HOLD": "Resolve the failed checks and rerun the same cases before expanding.",
        "STOP": "Pause expansion. Reproduce the flagged effects and rerun the full suite.",
    }
    lines.extend(["", next_step[decision]])
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("input", nargs="?", help="JSON file or - for stdin")
    source.add_argument("--demo", action="store_true", help="Run the bundled synthetic example")
    parser.add_argument("--json", action="store_true", help="Output machine-readable evidence")
    args = parser.parse_args()
    try:
        path = DEMO if args.demo else args.input
        raw = sys.stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8")
        report = evaluate(json.loads(raw, object_pairs_hook=strict_dict))
    except (ValueError, OSError, RecursionError) as exc:
        report = {"decision": "INVALID", "error": str(exc)}
    print(json.dumps(report, indent=2, sort_keys=True) if args.json else markdown(report))
    return CODES[report["decision"]]


if __name__ == "__main__":
    sys.exit(main())

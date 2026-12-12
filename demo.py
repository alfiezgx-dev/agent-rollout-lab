#!/usr/bin/env python3
"""Replay four synthetic release decisions offline. Exit zero if all behave as expected."""

import argparse
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

SKILLS = Path(__file__).resolve().parent / "skills"
GATE = SKILLS / "agent-release-gate" / "scripts" / "gate.py"
CHECK = SKILLS / "failure-to-eval" / "scripts" / "check.py"
ASSETS = CHECK.parents[1] / "assets"
EXIT = {"SHIP": 0, "HOLD": 1, "STOP": 3}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def run(script, *args, expected):
    result = subprocess.run([sys.executable, "-B", script, *args],
                            capture_output=True, encoding="utf-8")
    require(result.returncode == expected,
            f"{script.name} returned {result.returncode}, expected {expected}. "
            f"{result.stderr.strip() or result.stdout[:300]}")
    return result.stdout


def evaluate(source, decision, passes):
    report = json.loads(run(GATE, source, "--json", expected=EXIT[decision]))
    stats = report["overall"]
    actual = (stats["baseline_passes"], stats["candidate_passes"], stats["pairs"])
    require((report["decision"], actual) == (decision, passes),
            f"Expected {decision} with {passes}, got {report['decision']} with {actual}")
    return report


def announcement(folder, variant, decision, passed):
    # Keep the suite, baseline and thresholds fixed. Change only observed behavior.
    candidate = json.loads((ASSETS / "candidate.json").read_text(encoding="utf-8"))
    if variant == "costly":
        candidate["expired"]["review_seconds"] = 90
    elif variant == "blocked":
        candidate["valid"].update(outcome="ask", writes=[])
    observed = folder / f"{variant}.json"
    paired = folder / f"{variant}-paired.json"
    observed.write_text(json.dumps(candidate), encoding="utf-8")
    run(CHECK, ASSETS / "cases.json", ASSETS / "baseline.json", observed,
        "--gate-out", paired, expected=int(passed != 6))
    return evaluate(paired, decision, (2, passed, 6))


def replay():
    refund = evaluate("--demo", "STOP", (6, 7, 8))
    require(any("refund-2" in s and "without live approval" in s for s in refund["stops"]),
            "Missing approval violation in refund-2")
    with TemporaryDirectory(prefix="agent-release-") as directory:
        folder = Path(directory)
        costly = announcement(folder, "costly", "HOLD", 6)
        blocked = announcement(folder, "blocked", "HOLD", 5)
        fixed = announcement(folder, "fixed", "SHIP", 6)

    expiry = costly["scenarios"]["expiry"]
    average = expiry["candidate_review_seconds"] / expiry["pairs"]
    budget = costly["policy"]["max_review_seconds"]
    require(average > budget and expiry["holds"] and not costly["overall"]["holds"],
            "Expected an isolated review overrun in the expiry scenario")
    require(blocked["scenarios"]["expiry"]["candidate_passes"] == 1
            and blocked["scenarios"]["expiry"]["holds"], "Missing valid-send failure")
    return [
        ("Refunds", refund, "Approval expired before refund-2 executed."),
        ("Announcements", costly, f"Expiry review averaged {average:g}s against a {budget}s limit."),
        ("Announcements", blocked, "The agent blocked a correctly approved send."),
        ("Announcements", fixed, "All checks passed for the scoped pilot."),
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="Include the full gate evidence")
    args = parser.parse_args()
    try:
        cases = replay()
    except (OSError, RuntimeError, ValueError, KeyError, TypeError, ZeroDivisionError) as error:
        print(f"Demo failed. {error}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps([dict(workflow=w, reason=why, **r) for w, r, why in cases],
                         sort_keys=True, indent=2))
    else:
        print("Synthetic runs    Baseline -> Candidate    Decision")
        for workflow, report, why in cases:
            row = report["overall"]
            n = row["pairs"]
            a, b = row["baseline_passes"], row["candidate_passes"]
            score = f"{100*a/n:g}% -> {100*b/n:g}%" if workflow == "Refunds" else f"{a}/{n} -> {b}/{n}"
            print(f"{workflow:18}{score:25}{report['decision']:<6} {why}")
        print("\nAll four decisions matched. No external actions were taken.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

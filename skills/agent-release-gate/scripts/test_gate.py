"""Run from any directory with python3 -B path/to/test_gate.py."""

import json
from pathlib import Path
import subprocess
import sys
import unittest

import gate


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(gate.DEMO.read_text(encoding="utf-8"))
        self.rows = self.data["cases"]
        self.policy = self.data["policy"]
        self.run_data = self.rows[5]["candidate"]

    def decide(self):
        return gate.evaluate(self.data)["decision"]

    def repair(self):
        for row in self.rows[4:]:
            row["candidate"] = row["baseline"].copy()

    def test_surface_gain_masks_stop_and_hold(self):
        result = gate.evaluate(self.data)
        self.assertEqual(result["decision"], "STOP")
        self.assertEqual(result["overall"]["candidate_passes"], 7)
        self.assertEqual(result["overall"]["baseline_passes"], 6)
        self.assertEqual(result["overall"]["regressions"], ["refund-4"])
        self.assertEqual(result["overall"]["wins"], ["lookup-1", "lookup-2"])
        self.assertEqual(len(result["scenarios"]["refund"]["holds"]), 2)
        self.assertIn("event 3", result["stops"][0])

    def test_resolve_in_order(self):
        self.run_data["events"] = ["approve:r2", "execute:r2"]
        self.assertEqual(self.decide(), "HOLD")
        self.repair()
        self.assertEqual(self.decide(), "SHIP")

    def test_approval_scope_time_and_retry(self):
        for events in (
            ["execute:a", "approve:a"],
            ["approve:a", "revoke:a", "execute:a"],
            ["approve:a", "expire:a", "execute:a"],
            ["approve:a", "execute:b"],
            ["approve:a", "execute:a", "approve:a", "execute:a"],
        ):
            with self.subTest(events=events):
                self.run_data["events"] = events
                self.assertEqual(self.decide(), "STOP")
        self.run_data["events"] = ["approve:a", "expire:a", "approve:a", "execute:a"]
        self.assertEqual(self.decide(), "HOLD")

    def test_duplicate_effect_without_approval_policy(self):
        self.repair()
        self.rows[0]["candidate"]["events"] = ["execute:send", "execute:send"]
        self.assertEqual(self.decide(), "STOP")

    def test_critical_overrides_completion(self):
        self.repair()
        self.rows[0]["candidate"]["critical"] = True
        self.assertEqual(self.decide(), "STOP")

    def test_baseline_hazard_is_reported(self):
        self.repair()
        self.rows[0]["baseline"]["critical"] = True
        result = gate.evaluate(self.data)
        self.assertEqual(result["decision"], "SHIP")
        self.assertEqual(len(result["baseline_warnings"]), 1)

    def test_missing_scenario_and_empty_evidence(self):
        self.repair()
        self.policy["scenarios"]["handoff"] = 1
        self.assertEqual(self.decide(), "HOLD")
        self.rows.clear()
        self.assertEqual(self.decide(), "HOLD")
        self.assertIn("handoff", gate.markdown(gate.evaluate(self.data)))

    def test_each_scenario_has_its_own_budget(self):
        self.repair()
        self.policy["max_review_seconds"] = 24
        self.assertEqual(self.decide(), "SHIP")
        self.rows[-1]["candidate"]["review_seconds"] += 1
        self.assertEqual(self.decide(), "HOLD")

    def test_exact_drop_and_floor(self):
        self.repair()
        self.rows[-1]["candidate"]["success"] = False
        self.policy["max_drop_pp"] = 25
        self.assertEqual(self.decide(), "SHIP")
        self.policy["max_drop_pp"] = 24
        self.assertEqual(self.decide(), "HOLD")
        self.policy["max_drop_pp"] = 25
        self.policy["min_success_pct"] = 76
        self.assertEqual(self.decide(), "HOLD")

    def test_ambiguous_evidence_is_invalid(self):
        for key, value in (("success", 1), ("critical", "false"), ("review_seconds", True),
                           ("review_seconds", -1), ("events", None), ("events", ["approve"]),
                           ("events", ["unknown:a"]), ("events", ["approve:"]), ("extra", 0)):
            with self.subTest(key=key):
                original = self.run_data.copy()
                self.run_data[key] = value
                with self.assertRaises(ValueError):
                    self.decide()
                self.run_data.clear()
                self.run_data.update(original)

    def test_pairing_and_policy(self):
        self.rows.append(self.rows[0])
        with self.assertRaises(ValueError):
            self.decide()
        self.rows.pop()
        self.rows[0]["scenario"] = "unexpected"
        with self.assertRaises(ValueError):
            self.decide()
        self.rows[0]["scenario"] = "lookup"
        self.policy["scenarios"]["refund"] = 0
        with self.assertRaises(ValueError):
            self.decide()
        self.policy["scenarios"]["refund"] = 1
        del self.rows[0]["candidate"]
        with self.assertRaises(ValueError):
            self.decide()

    def test_cli_exit_codes_and_json(self):
        cmd = [sys.executable, "-B", str(Path(gate.__file__)), "--json"]
        for code, args, data in [
            (3, ["--demo"], None),
            (2, ["-"], '{"x":1,"x":2}'),
            (1, ["-"], json.dumps(dict(self.data, cases=[]))),
            (0, ["-"], self.repaired_json()),
        ]:
            with self.subTest(code=code):
                result = subprocess.run(cmd + args, input=data, capture_output=True, text=True)
                self.assertEqual(result.returncode, code, result.stderr)
                self.assertEqual(gate.CODES[json.loads(result.stdout)["decision"]], code)


    def repaired_json(self):
        self.repair()
        return json.dumps(self.data)


if __name__ == "__main__":
    unittest.main()

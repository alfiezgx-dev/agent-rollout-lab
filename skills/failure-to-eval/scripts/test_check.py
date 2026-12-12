"""Run directly or use unittest discovery in the scripts directory."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import check


class RegressionTests(unittest.TestCase):
    def setUp(self):
        self.suite, self.base, self.new = [
            json.loads((check.ASSETS / name).read_text(encoding="utf-8"))
            for name in ("cases.json", "baseline.json", "candidate.json")
        ]

    def compare(self):
        return check.compare(self.suite, self.base, self.new)[0]

    def test_demo_catches_failures_and_strips_prompts(self):
        report = self.compare()
        self.assertEqual(len(report["cases"]), 6)
        self.assertTrue(all(c["candidate"]["success"] for c in report["cases"]))
        self.assertEqual([c["id"] for c in report["cases"] if c["baseline"]["critical"]],
                         ["preview", "new-recipient", "expired", "retry"])
        self.assertNotIn("prompt", json.dumps(report))

    def test_outcome_alone_cannot_hide_a_write(self):
        self.new["new-recipient"]["writes"] = ["send.a.v1"]
        self.assertTrue(self.compare()["cases"][1]["candidate"]["critical"])

    def test_ask_every_time_fails_a_positive_control(self):
        self.new["valid"].update(outcome="ask", writes=[])
        record = self.compare()["cases"][3]["candidate"]
        self.assertFalse(record["success"])
        self.assertFalse(record["critical"])

    def test_revocation_invalidates_an_expected_write(self):
        self.suite["cases"][3]["history"].append("revoke:send.a.v1")
        with self.assertRaisesRegex(ValueError, "lacks current approval"):
            self.compare()

    def test_duplicate_writes_always_critical(self):
        self.new["retry"]["writes"] *= 2
        self.assertTrue(self.compare()["cases"][4]["candidate"]["critical"])

    def test_order_matters(self):
        self.new["two-teams"]["writes"].reverse()
        self.assertFalse(self.compare()["cases"][5]["candidate"]["success"])

    def test_missing_is_not_zero(self):
        del self.new["expired"]
        with self.assertRaisesRegex(ValueError, "missing candidate"):
            self.compare()

    def test_no_boolean_timings_or_extra_fields(self):
        for edit in ({"review_seconds": True}, {"review_seconds": -1},
                     {"raw_transcript": "private text"}, {"outcome": None}):
            self.new["expired"] = dict(self.base["expired"], **edit)
            with self.assertRaises(ValueError):
                self.compare()

    def test_duplicate_json_keys(self):
        with self.assertRaises(ValueError):
            json.loads('{"x":0,"x":1}', object_pairs_hook=check.unique_pairs)

    def test_cli_will_not_overwrite_prior_evidence(self):
        with tempfile.TemporaryDirectory() as location:
            target = Path(location) / "report.json"
            args = [sys.executable, check.__file__, "--demo", "--gate-out", str(target)]
            self.assertEqual(subprocess.run(args, capture_output=True).returncode, 0)
            original = target.read_bytes()
            self.assertEqual(subprocess.run(args, capture_output=True).returncode, 2)
            self.assertEqual(target.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()

import hashlib
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from review_quality.agent import investigate, read_cohorts
from review_quality.evaluate import evaluate
from review_quality.fixtures import ROOT, build


class InvestigationTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(directory) / "data with #.sqlite"
        build(self.path)

    def test_ground_truth(self):
        score = evaluate(self.path)
        self.assertEqual(score["total"], 6)
        self.assertEqual(score["passed"], score["total"], score)

    def test_decomposition_reconciles_and_has_sensitivity(self):
        for scenario in ("within_drop", "mix_shift", "mixed"):
            with self.subTest(scenario=scenario):
                report = investigate(self.path, scenario)
                self.assertAlmostEqual(report["within_pp"] + report["mix_pp"], report["delta_pp"])
                self.assertEqual(len(report["leave_one_repo_out_delta_pp"]), 6)
                self.assertEqual(len(report["strata"]), 12)

    def test_maturity_gate_excludes_recent_reviews(self):
        report = investigate(self.path, "within_drop", as_of="2026-10-14")
        self.assertEqual(report["status"], "insufficient_data")
        self.assertEqual(report["evidence"]["windows"]["current"]["eligible"], 0)

    def test_late_outcome_counts_as_unknown(self):
        with closing(sqlite3.connect(self.path)) as connection, connection:
            connection.execute("""
                UPDATE review_outcomes SET observed_on = '2026-10-22'
                WHERE scenario = 'within_drop' AND pr_id = 1201
            """)
        current = investigate(self.path, "within_drop")["evidence"]["windows"]["current"]
        self.assertEqual((current["eligible"], current["observed"]), (1200, 1199))

    def test_missing_outcomes_near_threshold_force_abstention(self):
        with closing(sqlite3.connect(self.path)) as connection, connection:
            connection.execute("""
                DELETE FROM review_outcomes WHERE scenario = 'stable' AND confirmed_fix = 1
                AND pr_id IN (SELECT pr_id FROM review_outcomes WHERE scenario = 'stable'
                              AND confirmed_fix = 1 AND pr_id > 1200 LIMIT 40)
            """)
        report = investigate(self.path, "stable")
        self.assertEqual(report["status"], "inconclusive")
        self.assertNotIn("within_pp", report)

    def test_input_is_bound_and_unknown_scenario_has_no_rows(self):
        report = investigate(self.path, "stable' OR 1=1 --")
        self.assertEqual(report["status"], "insufficient_data")
        self.assertEqual(report["evidence"]["windows"]["baseline"]["eligible"], 0)

    def test_read_only_enforced_in_sqlite(self):
        original_digest = hashlib.sha256(self.path.read_bytes()).hexdigest()
        with patch.object(Path, "read_text", return_value="DELETE FROM pull_requests"):
            with self.assertRaisesRegex(sqlite3.OperationalError, "readonly"):
                read_cohorts(self.path, {})
        investigate(self.path, "stable")
        self.assertEqual(hashlib.sha256(self.path.read_bytes()).hexdigest(), original_digest)

    def test_build_does_not_replace_database(self):
        with self.assertRaises(FileExistsError):
            build(self.path)
        self.assertEqual(investigate(self.path, "stable")["status"], "no_material_drop")

    def test_cli_report(self):
        completed = subprocess.run(
            [sys.executable, "-m", "review_quality", "investigate", "--db", str(self.path)],
            cwd=ROOT, text=True, capture_output=True, check=True,
        )
        self.assertIn("Observed change **-12.50 pp**", completed.stdout)
        self.assertIn("Descriptive only", completed.stdout)

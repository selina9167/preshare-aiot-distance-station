import csv
from decimal import Decimal
from pathlib import Path
import tempfile
import unittest
from analysis.reproduce_part1_metrics import ROOT, load_metrics, calculate

class Part1EvidenceTests(unittest.TestCase):
    def test_report_transcription_matches_derived_claims(self):
        actual = calculate(load_metrics(ROOT / "data/part1_metrics.csv"))
        self.assertEqual(actual["candidate_minus_original"], Decimal("-0.02784"))
        self.assertEqual(actual["candidate_minus_natural"], Decimal("-0.03821"))
        self.assertEqual(actual["candidate_swap_minus_original_swap"], Decimal("0.00531"))

    def modified_csv(self, change):
        with (ROOT / "data/part1_metrics.csv").open(encoding="utf-8") as stream:
            rows = list(csv.DictReader(stream))
        change(rows)
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        path = Path(temp.name) / "metrics.csv"
        with path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        return path

    def test_duplicate_pair_is_not_silently_overwritten(self):
        path = self.modified_csv(lambda rows: rows.append(dict(rows[0])))
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            load_metrics(path)

    def test_invalid_numeric_values_rejected(self):
        for value in ["NaN", "Infinity", "1.1", "-0.1", "text"]:
            with self.subTest(value=value):
                path = self.modified_csv(lambda rows: rows[0].update(similarity=value))
                with self.assertRaises(ValueError):
                    load_metrics(path)

if __name__ == "__main__":
    unittest.main()

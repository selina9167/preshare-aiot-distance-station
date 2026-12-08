"""Recalculate supplied Part1 values only; no network, image upload or inference."""
import argparse
import csv
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
EXPECTED = {"original", "natural", "candidate", "original_swap", "candidate_swap", "target_candidate_swap"}

def load_metrics(path):
    rows = {}
    with Path(path).open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        if not {"pair_id", "reference", "candidate", "similarity", "evidence"}.issubset(reader.fieldnames or []):
            raise ValueError("Missing CSV columns")
        for row in reader:
            key = row["pair_id"]
            if key in rows:
                raise ValueError("Duplicate pair_id: " + key)
            try:
                score = Decimal(row["similarity"])
            except InvalidOperation as error:
                raise ValueError("Invalid score: " + key) from error
            if not score.is_finite() or not 0 <= score <= 1:
                raise ValueError("Score outside [0,1]: " + key)
            if row["evidence"] != "part1_report":
                raise ValueError("Unexpected evidence label")
            rows[key] = score
    if set(rows) != EXPECTED:
        raise ValueError("Unexpected or missing pair_id")
    return rows

def calculate(rows):
    return {
        "candidate_minus_original": rows["candidate"] - rows["original"],
        "candidate_minus_natural": rows["candidate"] - rows["natural"],
        "candidate_swap_minus_original_swap": rows["candidate_swap"] - rows["original_swap"],
    }

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, default=ROOT / "data/part1_metrics.csv")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    values = load_metrics(args.csv)
    result = {
        "source": "User-supplied Part1 report, representative case dated2026-11-26",
        "csv_sha256": hashlib.sha256(args.csv.read_bytes()).hexdigest(),
        "scores": {key: str(value) for key, value in values.items()},
        "differences": {key: format(value, ".5f") for key, value in calculate(values).items()},
        "threshold": None, "attack_success_rate": None,
        "inference_executed": False,
        "conclusion": "Input candidate score decreases, but swap score does not improve; privacy protection is not established.",
    }
    text = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        with args.output.open("x", encoding="utf-8") as stream:
            stream.write(text + "\n")
    print(text)

if __name__ == "__main__":
    main()

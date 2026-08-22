#!/usr/bin/env python
"""Score the adversarial corpus with the same arithmetic the shipped harness uses.

Reuses `scripts/eval_extraction.py`'s `values_match` and its 0.85 review
threshold so the numbers here are directly comparable to the README table.

Run:  backend/.venv/bin/python audit/adversarial/run_adversarial.py
      backend/.venv/bin/python audit/adversarial/run_adversarial.py --verbose
"""

from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1] / "backend"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(HERE))

from corpus_adversarial import CASES  # noqa: E402
from eval_extraction import REVIEW_THRESHOLD, SCORED_FIELDS, values_match  # noqa: E402

from app.services.extract.base import ExtractionContext  # noqa: E402
from app.services.extract.rules import RuleBasedExtractor  # noqa: E402
from app.services.validate import validate_extraction  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verbose", action="store_true", help="print every wrong field")
    args = parser.parse_args()

    total = hits = silent = flagged_errors = false_alarms = 0
    per_case: list[tuple[str, str, int, int, int]] = []
    silent_by_field: dict[str, int] = defaultdict(int)
    details: list[str] = []

    for adversarial in CASES:
        context = ExtractionContext()
        result = RuleBasedExtractor().extract(adversarial.text, context)
        validate_extraction(result, vat_rate_percent=float(context.vat_rate_percent))

        case_hits = case_total = case_silent = 0
        for name in SCORED_FIELDS:
            if name in adversarial.unscored or name not in adversarial.expected:
                continue
            case_total += 1
            total += 1
            entry = result.get(name)
            actual = entry.value
            expected = adversarial.expected[name]
            low_confidence = entry.confidence < REVIEW_THRESHOLD

            if expected is None:
                # Correct behaviour is to return nothing at all.
                correct = not entry.is_present
            else:
                correct = values_match(name, expected, actual)

            if correct:
                hits += 1
                case_hits += 1
                if low_confidence:
                    false_alarms += 1
            elif low_confidence:
                flagged_errors += 1
                if args.verbose:
                    details.append(f"  {adversarial.case_id} {name}: expected {expected!r}, "
                                   f"got {actual!r}  [flagged conf={entry.confidence:.2f}]")
            else:
                silent += 1
                case_silent += 1
                silent_by_field[name] += 1
                details.append(f"  {adversarial.case_id} {name}: expected {expected!r}, "
                               f"got {actual!r}  [SILENT conf={entry.confidence:.2f}]")

        per_case.append((adversarial.case_id, adversarial.title, case_hits, case_total, case_silent))

    print(f"\nAdversarial corpus: {len(CASES)} documents, {total} scored fields")
    print(f"Field accuracy:      {hits / total:>7.1%}  ({hits}/{total})")
    print(f"Wrong fields:        {total - hits} ({(total - hits) / total:.1%})")
    print(f"  caught (low conf): {flagged_errors}")
    print(f"  SILENT:            {silent}")
    print(f"Silent error rate:   {silent / total:>7.2%} of all fields")
    print(f"False alarms:        {false_alarms} correct fields flagged "
          f"({false_alarms / total:.1%})")
    if silent_by_field:
        print("Silent errors by field: " + ", ".join(
            f"{name}={count}" for name, count in
            sorted(silent_by_field.items(), key=lambda pair: -pair[1])))

    print("\nPer document:")
    print(f"  {'id':<5} {'accuracy':>9}  {'silent':>6}  title")
    for case_id, title, case_hits, case_total, case_silent in per_case:
        marker = "  <-- " if case_silent else "       "
        print(f"  {case_id:<5} {case_hits / case_total:>8.0%}   {case_silent:>6}{marker}{title}")

    if details:
        print("\nWrong fields:")
        for line in details:
            print(line)
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python
"""Is the confidence score calibrated? (audit Workstream 1)

The whole product safety story rests on one number: fields at confidence >= 0.85
are trusted, everything below goes to a human. That is only a defensible line if
confidence behaves like a probability — i.e. if the observed error rate in the
>=0.85 bucket is close to 1 - 0.85.

This script buckets every scored field prediction by its reported confidence and
prints the observed error rate per bucket. It also measures the distribution of
`overall_confidence`, which is what decides how often the pipeline escalates to
the paid LLM (HUJJAT_LLM_ESCALATION_THRESHOLD, default 0.80) — the input the
financial model's per-document cost depends on.

Run:  backend/.venv/bin/python audit/adversarial/calibration.py --count 300 --noise 0.02
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from eval_extraction import (  # noqa: E402
    SCORED_FIELDS,
    build_registry,
    run_one,
    values_match,
)

from app.core.config import settings  # noqa: E402
from app.testing.corpus import random_invoice  # noqa: E402

BUCKETS = [
    (0.00, 0.40), (0.40, 0.55), (0.55, 0.65), (0.65, 0.75),
    (0.75, 0.85), (0.85, 0.90), (0.90, 0.94), (0.94, 1.01),
]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=300)
    parser.add_argument("--seed", type=int, default=1000)
    parser.add_argument("--noise", type=float, default=0.02)
    parser.add_argument("--registry", action="store_true")
    args = parser.parse_args()

    registry = build_registry() if args.registry else None
    totals: dict[tuple[float, float], int] = defaultdict(int)
    errors: dict[tuple[float, float], int] = defaultdict(int)
    exact: Counter[float] = Counter()
    exact_errors: Counter[float] = Counter()
    overall: list[float] = []

    for index in range(args.count):
        seed = args.seed + index
        spec = random_invoice(seed=seed)
        try:
            result, _ = run_one(spec, seed, False, noise=args.noise, registry=registry)
        except Exception:
            continue
        expected = spec.expected_fields()
        overall.append(result.overall_confidence)

        for name in SCORED_FIELDS:
            entry = result.get(name)
            confidence = float(entry.confidence)
            wrong = not values_match(name, expected[name], entry.value)
            for bucket in BUCKETS:
                if bucket[0] <= confidence < bucket[1]:
                    totals[bucket] += 1
                    errors[bucket] += wrong
                    break
            rounded = round(confidence, 2)
            exact[rounded] += 1
            exact_errors[rounded] += wrong

    print(f"\nCalibration — {args.count} documents, noise={args.noise:.0%}, "
          f"registry={'on' if args.registry else 'off'}")
    print("\nIf confidence were a probability, 'observed error' should be close to "
          "'1 - confidence'.\n")
    print(f"  {'confidence bucket':<20} {'n':>7} {'observed error':>15} "
          f"{'implied by mid':>15} {'gap':>8}")
    for bucket in BUCKETS:
        count = totals[bucket]
        if not count:
            continue
        observed = errors[bucket] / count
        midpoint = (bucket[0] + min(bucket[1], 1.0)) / 2
        implied = 1 - midpoint
        print(f"  [{bucket[0]:.2f}, {bucket[1]:.2f})       {count:>7} "
              f"{observed:>14.1%} {implied:>15.1%} {observed - implied:>+8.1%}")

    trusted = sum(totals[bucket] for bucket in BUCKETS if bucket[0] >= 0.85)
    trusted_errors = sum(errors[bucket] for bucket in BUCKETS if bucket[0] >= 0.85)
    print(f"\n  Trusted (>= 0.85):   {trusted} fields, "
          f"{trusted_errors} wrong = {trusted_errors / trusted:.2%} error rate")
    print(f"  Reviewed (< 0.85):   {sum(totals[b] for b in BUCKETS if b[0] < 0.85)} fields, "
          f"{sum(errors[b] for b in BUCKETS if b[0] < 0.85)} wrong")

    print("\nDistinct confidence values actually emitted "
          "(a calibrated score would be continuous):")
    for value, count in sorted(exact.items()):
        share = count / sum(exact.values())
        error_rate = exact_errors[value] / count
        print(f"  {value:.2f}  n={count:<6} {share:>6.1%} of all fields   "
              f"error rate {error_rate:>6.1%}")

    if overall:
        overall.sort()
        escalation = settings.llm_escalation_threshold
        below = sum(1 for value in overall if value < escalation)
        print("\nDocument-level overall_confidence (drives LLM escalation):")
        print(f"  mean   {sum(overall) / len(overall):.3f}")
        print(f"  p10    {overall[len(overall) // 10]:.3f}")
        print(f"  median {overall[len(overall) // 2]:.3f}")
        print(f"  p90    {overall[len(overall) * 9 // 10]:.3f}")
        print(f"  below the {escalation:.2f} escalation threshold: "
              f"{below}/{len(overall)} = {below / len(overall):.1%} of documents "
              f"would call the LLM")
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

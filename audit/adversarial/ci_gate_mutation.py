#!/usr/bin/env python
"""Can the CI accuracy gate ever fail? (audit Workstream 1)

CI runs `eval_extraction.py --count 200 --fail-under 0.98` on the *clean*
synthetic corpus, which scores 100.0%. This script asks the only question that
matters about a gate: what would have to break for it to go red?

It applies two mutations to the running process and re-scores:

  1. Delete every lexicon entry the synthetic corpus never prints (73% of the
     mapped vocabulary). This is the domain knowledge the product sells.
  2. Delete the whole Cyrillic half of the lexicon, i.e. break Russian and
     Uzbek Cyrillic invoices entirely.

Run:  backend/.venv/bin/python audit/adversarial/ci_gate_mutation.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from eval_extraction import SCORED_FIELDS, run_one, values_match  # noqa: E402

from app.services.extract import rules  # noqa: E402
from app.testing.corpus import _LABELS, random_invoice  # noqa: E402

GATE = 0.98
COUNT = 200
SEED = 1000


def score() -> float:
    hits = total = 0
    for index in range(COUNT):
        seed = SEED + index
        spec = random_invoice(seed=seed)
        try:
            result, _ = run_one(spec, seed, False, noise=0.0, registry=None)
        except Exception:
            total += len(SCORED_FIELDS)
            continue
        expected = spec.expected_fields()
        for name in SCORED_FIELDS:
            total += 1
            hits += values_match(name, expected[name], result.get(name).value)
    return hits / total


def rebuild_index(keep) -> None:
    rules._LABEL_INDEX[:] = sorted(
        ((key, rules.fold(label))
         for key, labels in rules._SCAN_LABELS.items()
         for label in labels if keep(key, label)),
        key=lambda pair: len(pair[1]),
        reverse=True,
    )


def main() -> int:
    baseline_index = list(rules._LABEL_INDEX)
    printed = {rules.fold(value) for labels in _LABELS.values() for value in labels.values()}

    baseline = score()
    print(f"\nCI gate is `--fail-under {GATE}` on the clean corpus, {COUNT} documents.\n")
    print(f"  unmutated                                          {baseline:>7.1%}  "
          f"{'PASS' if baseline >= GATE else 'FAIL'}")

    # Mutation 1: keep only the labels the corpus actually prints.
    rebuild_index(lambda key, label: rules.fold(label) in printed)
    kept = len(rules._LABEL_INDEX)
    mutated = score()
    print(f"  after deleting every label the corpus never prints  {mutated:>7.1%}  "
          f"{'PASS' if mutated >= GATE else 'FAIL'}"
          f"   ({len(baseline_index) - kept} of {len(baseline_index)} entries deleted)")

    # Mutation 2: delete the entire Cyrillic vocabulary.
    rules._LABEL_INDEX[:] = baseline_index
    rebuild_index(lambda key, label: not any(
        "Ѐ" <= char <= "ӿ" for char in label))
    latin_only = len(rules._LABEL_INDEX)
    mutated2 = score()
    print(f"  after deleting the entire Cyrillic vocabulary       {mutated2:>7.1%}  "
          f"{'PASS' if mutated2 >= GATE else 'FAIL'}"
          f"   ({len(baseline_index) - latin_only} of {len(baseline_index)} entries deleted)")

    rules._LABEL_INDEX[:] = baseline_index
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

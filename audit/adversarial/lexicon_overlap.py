#!/usr/bin/env python
"""Quantify the circularity between the corpus generator and the extractor.

Workstream 1 asks: how many of the label spellings the synthetic generator
prints appear verbatim in the extractor's own lexicon? Any label that is in
both files is a value the parser was guaranteed to find, so the accuracy it
contributes is a tautology rather than a measurement.

Run:  backend/.venv/bin/python audit/adversarial/lexicon_overlap.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(ROOT))

from app.services.extract import lexicon  # noqa: E402
from app.services.extract.rules import fold  # noqa: E402
from app.testing.corpus import _LABELS  # noqa: E402

# Generator label key -> the lexicon tuple the extractor matches it against.
MAPPING: dict[str, tuple[str, ...]] = {
    "number": lexicon.INVOICE_NUMBER_LABELS,
    "date": lexicon.DATE_LABELS,
    "vendor": lexicon.VENDOR_LABELS,
    "buyer": lexicon.BUYER_LABELS,
    "tin": lexicon.TIN_LABELS,
    "address": lexicon.ADDRESS_LABELS,
    "contract": lexicon.CONTRACT_LABELS,
    "subtotal": lexicon.SUBTOTAL_LABELS,
    "vat": lexicon.VAT_LABELS,
    "total": lexicon.TOTAL_WITH_VAT_LABELS,
    "col_index": lexicon.COLUMN_LABELS["index"],
    "col_desc": lexicon.COLUMN_LABELS["description"],
    "col_unit": lexicon.COLUMN_LABELS["unit"],
    "col_qty": lexicon.COLUMN_LABELS["quantity"],
    "col_price": lexicon.COLUMN_LABELS["unit_price"],
    "col_amount": lexicon.COLUMN_LABELS["amount"],
    "title": lexicon.DOCUMENT_TYPE_MARKERS["invoice"],
}


def main() -> int:
    rows: list[tuple[str, str, str, bool]] = []
    for style, labels in _LABELS.items():
        for key, printed in labels.items():
            target = MAPPING.get(key)
            if target is None:
                continue
            folded = fold(printed)
            covered = any(fold(entry) == folded for entry in target)
            rows.append((style, key, printed, covered))

    covered = sum(1 for row in rows if row[3])
    print(f"Generator label strings checked against the extractor lexicon: {len(rows)}")
    print(f"Present verbatim in the lexicon (after the same folding the parser uses): "
          f"{covered}  ({covered / len(rows):.0%})")
    print()
    misses = [row for row in rows if not row[3]]
    if misses:
        print("Generator labels NOT in the lexicon verbatim:")
        for style, key, printed, _ in misses:
            print(f"  {style:<13} {key:<11} {printed!r}")
    else:
        print("Every label the generator can print is already in the lexicon.")

    # The reverse direction: how much of the lexicon the corpus never exercises.
    print()
    total_lexicon = 0
    exercised = 0
    printed_forms = {fold(value) for labels in _LABELS.values() for value in labels.values()}
    for target in MAPPING.values():
        for entry in target:
            total_lexicon += 1
            if fold(entry) in printed_forms:
                exercised += 1
    print(f"Lexicon entries in the mapped fields: {total_lexicon}")
    print(f"Exercised by the corpus at all:       {exercised}  "
          f"({exercised / total_lexicon:.0%})")
    print(f"Never tested by any synthetic document: {total_lexicon - exercised}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

# Audit evidence — runnable

Every number in the audit files comes from one of these scripts. They import the
application and the shipped harness directly, so they measure the same code the
product runs, and they use `scripts/eval_extraction.py`'s own `values_match` and
0.85 review threshold so the results are comparable to the README table.

## Setup

```bash
cd backend
python -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
```

Each script creates its own throwaway SQLite database and storage directory under
`/tmp` and needs no services, API keys or network access.

## Run everything

```bash
cd backend
for s in lexicon_overlap ci_gate_mutation run_adversarial calibration \
         probe_tenancy probe_money probe_ops probe_upload_security \
         probe_llm_cost probe_flow_timing; do
  echo "=== $s ==="
  .venv/bin/python ../audit/adversarial/$s.py
done
```

## What each one establishes

| Script | Question | Headline result |
|---|---|---|
| `lexicon_overlap.py` | How circular is the accuracy measurement? | 50 of 51 generator labels are verbatim in the extractor's lexicon; 138 of 190 lexicon entries are never exercised |
| `ci_gate_mutation.py` | Can the CI accuracy gate fail? | Delete 104 of 138 lexicon entries — CI still passes at 100% |
| `corpus_adversarial.py` | 20 invoices the shipped generator cannot produce | Data module, no output of its own |
| `run_adversarial.py` | How does the extractor do on them? | **95.0%** field accuracy, 1 silent error (`--verbose` lists every wrong field) |
| `calibration.py` | Is confidence a probability? | 8 discrete values, not monotone. Cold start (default flags): ≥0.85 is wrong **9.6%**, the 0.75 bucket **77.8%**, **36.3%** of documents escalate. Steady state (`--registry`): 5.45%, 69.2%, 27.3% |
| `probe_tenancy.py` | Can company B reach company A's data? | **18/18 pass** — no cross-tenant path found |
| `probe_money.py` | Where does a wrong number reach the export? | 12 of 19 fail; M2 is the P0 credit-note sign loss |
| `probe_ops.py` | Deployment and production metrics | Forged session from the compose default key; `correction_rate` = 4.0 |
| `probe_upload_security.py` | Content-type trust, traversal, bombs | Traversal and filename injection safe; content type is trusted, files served inline |
| `probe_llm_cost.py` | What leaves the machine, and what it costs | 3,425 chars/call, ~1,538 prompt tokens; recomputed COGS $0.001929/page vs the model's $0.0019 |
| `probe_flow_timing.py` | How long does one document take? | Median 30 ms server-side; 2 clicks to confirm; line items read-only |

`probe_tenancy.py`, `probe_money.py`, `probe_ops.py` and
`probe_upload_security.py` exit non-zero when a check fails, so they can be wired
into CI as-is. Today `probe_tenancy.py` exits 0 and the other three exit 1.

`calibration.py` defaults to the cold-start case (no registry). Add `--registry`
for the steady-state case the README's 82.1% row uses:

```bash
.venv/bin/python ../audit/adversarial/calibration.py --count 300 --noise 0.02 --registry
```

## Failing tests left in the repository

`backend/tests/test_audit_p0_regressions.py` — three tests that fail on purpose,
proving F-01, F-02 and F-04, plus one passing test that pins the current silent
behaviour so a partial fix cannot hide it. Delete each one by fixing the defect
it describes.

```bash
cd backend && .venv/bin/python -m pytest tests/test_audit_p0_regressions.py -q
# 3 failed, 1 passed
```

## Adding an adversarial case

Append an `AdversarialCase` to `CASES` in `corpus_adversarial.py`. `text` is what
OCR would hand the extractor, `expected` uses the same field names as
`InvoiceSpec.expected_fields()`, and `None` means the correct behaviour is to
return nothing at all — which is how the VAT-exempt case (A11) is scored.
`why_generator_cannot_produce_it` is required and is the point of the exercise:
if the shipped generator can produce it, it belongs in `app/testing/corpus.py`
instead.

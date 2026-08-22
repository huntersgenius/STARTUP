# Workstream 1 — Are the accuracy numbers real?

Everything below was produced by running the code in this repository. Commands
are given so each number can be re-derived. Environment: Python 3.11.15, Linux,
commit `1492a32`, clean checkout, `backend/.venv` built from
`requirements-dev.txt`.

---

## 1. Reproducing the README table

`README.md:99-105` publishes five rows and says "Everything below is
reproducible from a clean checkout."

| README condition | README says | I measured | Command |
|---|---|---|---|
| Clean synthetic text, 300 documents | 100% / 0% | **100.0% / 0.00%** | `python scripts/eval_extraction.py --count 300` |
| Rendered to PDF, OCR chain, 60 documents | 100% / 0% | **100.0% / 0.00%** | `python scripts/eval_extraction.py --count 60 --via-pdf` |
| 2% simulated OCR character error rate | 75.9% / 14.0% | **no command produces this** | — |
| … plus validation | 75.9% / 8.6% | **76.3% / 6.45%** | `python scripts/eval_extraction.py --count 200 --noise 0.02` |
| … plus counterparty registry | 82.1% / **3.7%** | **82.0% / 3.65%** | `python scripts/eval_extraction.py --count 200 --noise 0.02 --registry` |

Two things follow.

**Rows 1, 2 and 5 reproduce.** Row 5 lands within a rounding step of the
published figure (1639/2000 = 81.95%, printed as 82.0%; the README says 82.1%).

**Rows 3 and 4 do not.** `scripts/eval_extraction.py:133` calls
`validate_extraction` unconditionally inside `run_one`, so there is no
"without validation" mode and row 3 cannot be produced by any documented
command. Row 4's stated silent error rate of 8.6% is 2.15 percentage points
worse than the 6.45% the command actually yields. I swept `--count` at 100, 200
and 300 (`75.0%/6.70%`, `76.3%/6.45%`, `76.3%/6.80%`) and none of them lands on
75.9%/8.6%.

The drift is **conservative** — the README understates the product on the metric
it says matters most — so this is a staleness problem, not an inflation
problem. It is still a P2, because the README's own claim of reproducibility is
the thing an investor spot-checks first.

**The README omits the number that matters most for 1C.** The harness prints
line-item row accuracy and the README table does not carry it:

```
2% noise:  Line-item row accuracy: 52.2%  (315/604)
```

Under the same conditions that produce the headline 82.1%, **fewer than half of
the line-item rows are correct**. Those rows become the `Товары` elements in the
CommerceML file. See F-08 for why that is worse than it sounds.

---

## 2. The tautology, quantified

The audit brief asks: how many of the generator's label variants appear verbatim
in the extractor's lexicon? Answer, from
`audit/adversarial/lexicon_overlap.py`:

```
Generator label strings checked against the extractor lexicon: 51
Present verbatim in the lexicon (after the same folding the parser uses): 50 (98%)

Generator labels NOT in the lexicon verbatim:
  uz_cyrillic   col_desc    'Товар (хизмат) номи'

Lexicon entries in the mapped fields:  190
Exercised by the corpus at all:         52  (27%)
Never tested by any synthetic document: 138
```

`app/testing/corpus.py:244-272` hard-codes exactly one label spelling per field
per script in `_LABELS`. `app/services/extract/lexicon.py` lists every spelling
the extractor knows. **50 of the 51 strings the generator can print are already
in the lexicon**, matched after the same `fold()` the parser applies. The one
exception (`Товар (хизмат) номи`) still resolves through the substring tier of
`_classify_column` at `rules.py:712-716`.

The corpus does not test the extractor. It tests 34 label strings against a
lookup table that contains those same 34 strings. The 100% is arithmetic, not
evidence.

The reverse direction is the more useful number: **138 of 190 lexicon entries —
73% of the product's stated domain knowledge — are never printed by any
synthetic document**, so nothing in the reported figures says whether they work.

---

## 3. The CI gate

`.github/workflows/ci.yml:41` runs
`eval_extraction.py --count 200 --fail-under 0.98` on the **clean** corpus,
which scores 100.0%. The noise path is never gated.

`audit/adversarial/ci_gate_mutation.py` asks what would have to break for it to
go red:

```
CI gate is `--fail-under 0.98` on the clean corpus, 200 documents.

  unmutated                                           100.0%  PASS
  after deleting every label the corpus never prints  100.0%  PASS   (104 of 138 entries deleted)
  after deleting the entire Cyrillic vocabulary         49.4%  FAIL   (80 of 138 entries deleted)
```

**You can delete 104 of the 138 lexicon entries — three quarters of the
accumulated domain knowledge the README calls "the product's accumulated domain
knowledge" — and CI stays green at 100%.** The gate does catch a catastrophic
break (removing Cyrillic entirely fails it), so it is a real smoke test. It is
not an accuracy gate, and calling it one in the README (`README.md:167-168`)
overstates it.

The gate is not *structurally* pinned at 1.00 — it can fail — but it can only
fail on damage large enough that a single manual test would also catch it.

---

## 4. Is the noise model like real OCR?

`corpus.py:448-482` weights corruption toward Latin/Cyrillic homoglyphs, digit
confusions, dropped Uzbek apostrophes, dropped and duplicated characters. That
is a better model than uniform random substitution and the authors deserve
credit for it. It still differs from real Tesseract and Cloud Vision output in
four ways, all of which bias the reported accuracy **upward**:

| Real OCR failure | Present in the noise model? |
|---|---|
| Independent per-character substitution | Yes — this is what the model does |
| Uzbek Cyrillic ў/қ/ғ/ҳ → Russian у/к/г/х | **No.** `_HOMOGLYPHS` (corpus.py:433-440) contains no entry for U+045E, U+049B, U+0493 or U+04B3 |
| Whole-line drops | **No.** `degrade_lines` only *merges* adjacent lines |
| Column boundaries lost inside a table row | **No.** `_row` (corpus.py:371-376) always emits fixed-width padded cells |
| Wrong reading order on a multi-column or skewed page | **No.** Line order is always the render order |
| Nothing recognised at all on a region (stamps, low contrast) | **No** |

The missing ў/қ/ғ/ҳ case is the important one, because it is the exact failure
the product's own script-detection story is built on
(`README.md:70-72`, `lexicon.py:83`). Adversarial case A05 below shows what
happens when it occurs.

Direction of bias: the noise model produces damage that is *local, uniform and
structure-preserving*. Real OCR damage is *clustered and structural*. The
extractor's recovery paths (label matching, `merge_numeric_tokens`, positional
table mapping) all survive local damage and all depend on structure. So the
82.1% figure is an upper bound on realistic scanned input, not a lower bound as
`corpus.py:12-13` claims.

---

## 5. Adversarial corpus — 20 documents the generator cannot produce

`audit/adversarial/corpus_adversarial.py` contains 20 invoices, each with a
stated reason the shipped generator has no code path for it, scored by
`audit/adversarial/run_adversarial.py` using the harness's own `values_match`
and 0.85 threshold.

```
Adversarial corpus: 20 documents, 200 scored fields
Field accuracy:        95.0%  (190/200)
Wrong fields:        10 (5.0%)
  caught (low conf): 9
  SILENT:            1
Silent error rate:     0.50% of all fields
False alarms:        10 correct fields flagged (5.0%)
```

**The rule extractor is substantially more robust to layout variety than I
expected going in, and that result should be reported as prominently as the
failures.** Documents the generator has no representation for at all — a second
table on the page, a two-page invoice with a repeated header, a supplier name
containing digits, a total written out in words, merged price/amount columns, a
buyer block printed above the supplier, per-line VAT rounding, an invoice number
of the form `12/2026`, label synonyms the corpus never prints, a prompt-injection
payload — all scored 100%.

The failures, with confidence as reported:

| Case | Field | Expected | Got | Confidence |
|---|---|---|---|---|
| A12 USD invoice | `currency` | `USD` | `UZS` | **0.90 — SILENT** |
| A01 stamp over totals | `subtotal` | 15 000 000,00 | `150` | 0.60 flagged |
| A01 | `vat_amount` | 1 800 000,00 | `18` | 0.60 flagged |
| A05 Russified Cyrillic | `vat_amount` | 3 600 000,00 | *(absent)* | 0.00 flagged |
| A06 skewed photo | `invoice_number` | 1180 | *(absent)* | 0.00 flagged |
| A06 | `vendor_tin` | 301028694 | *(absent)* | 0.00 flagged |
| A06 | `buyer_tin` | 205008056 | *(absent)* | 0.00 flagged |
| A09 credit note | `subtotal` | **-3 750 000,00** | `3750000.00` | 0.60 flagged |
| A09 | `total_amount` | **-4 200 000,00** | `4200000.00` | 0.60 flagged |
| A11 VAT-exempt | `vat_amount` | *(none)* | `461` | 0.60 flagged |

Reproduce: `backend/.venv/bin/python audit/adversarial/run_adversarial.py --verbose`

Three of these are findings in their own right:

**A09 — the sign is stripped, not misread.** `_VALUE_SEPARATORS` at
`rules.py:68` is `" \t:=—–-№#"`, and `scan_labels` at `rules.py:155` calls
`.strip(_VALUE_SEPARATORS)` on the text after a label. That strips a leading
minus sign. In A09 the VAT line survived because its `(12%)` prefix keeps the
sign away from the strip; in the variant where all three totals lose the sign
together the document balances perfectly and nothing is flagged. See
finding F-01 in [01-findings.md](01-findings.md) — the audit's first P0.

**A11 — `461` is the article of the Tax Code, not a VAT amount.** The line
`QQS to'lovchisi emas (Soliq kodeksi 461-modda)` contains the token `qqs`, so
`_extract_totals` binds to it and `parse_amount` takes the first number it
finds. A VAT-exempt supplier's invoice acquires 461 soʻm of input VAT.

**A05 — the Russified Cyrillic case.** The lexicon deliberately spells
`ққс` with U+049A (`lexicon.py:83` calls this out explicitly), so `ККС` with
Russian К matches nothing. `Жами ККС билан` then falls through to the shorter
`жами` label, which is already taken by the subtotal, so the grand total is
missing entirely and gets synthesised at `rules.py:663-669` as
`subtotal × 1.12` at confidence 0.45. It was right here only because the
document really is at 12%; on the A18 historic-rate document the same path would
produce a confidently wrong total.

**Limit of this corpus, stated plainly.** These are text-level documents — they
probe layout, vocabulary and arithmetic, not character recognition. I did not
run a single real scan or photograph through Tesseract or Cloud Vision, because
neither is available in this environment (see the closing note on confidence).
A05 and A06 approximate two OCR failure shapes; they do not measure OCR.

---

## 6. Is the confidence score calibrated?

No. `audit/adversarial/calibration.py --count 300 --noise 0.02 --registry`:

```
  confidence bucket          n  observed error  implied by mid      gap
  [0.00, 0.40)           196         100.0%           80.0%   +20.0%
  [0.40, 0.55)            56          66.1%           52.5%   +13.6%
  [0.55, 0.65)           479          38.8%           40.0%    -1.2%
  [0.65, 0.75)            83          31.3%           30.0%    +1.3%
  [0.75, 0.85)            39          69.2%           20.0%   +49.2%
  [0.90, 0.94)           343          10.2%            8.0%    +2.2%
  [0.94, 1.01)          1804           4.5%            3.0%    +1.5%

  Trusted (>= 0.85):   2147 fields, 117 wrong = 5.45% error rate

Distinct confidence values actually emitted:
  0.00  n=196      6.5%   error rate 100.0%
  0.50  n=56       1.9%   error rate  66.1%
  0.55  n=17       0.6%   error rate  17.6%
  0.60  n=462     15.4%   error rate  39.6%
  0.65  n=83       2.8%   error rate  31.3%
  0.75  n=39       1.3%   error rate  69.2%
  0.90  n=343     11.4%   error rate  10.2%
  0.95  n=1804    60.1%   error rate   4.5%
```

Three conclusions.

**It is a lookup table, not a probability.** The score takes exactly eight
values, every one of them a hand-written constant in `rules.py:55-64`,
`templates.py:43-44` and `validate.py:37-38`. 60% of all fields carry the single
value 0.95 because they were found by a same-line label match. Nothing in the
system ever fits these numbers to observed outcomes.

**It is not monotone in correctness.** The 0.75 bucket has a **69.2%** error
rate; the 0.60 bucket has 39.6% and the 0.65 bucket 31.3%. A field the system
calls *more* likely to be right is in fact twice as likely to be wrong. Ordering
review work by confidence therefore does not order it by risk. `CONF_PATTERN =
0.75` (`rules.py:59`) is assigned to values found by fallback heuristics —
first-date-near-the-top, legal-form name detection — and those heuristics are
simply worse than the number suggests.

**Cold start is worse.** The table above is the steady state (`--registry`).
Without the registry — which is every pilot's first month — the same run gives:

```
  [0.75, 0.85)            54          77.8%           20.0%   +57.8%
  [0.94, 1.01)          1789          11.2%            3.0%    +8.2%
  Trusted (>= 0.85):   2089 fields, 201 wrong = 9.62% error rate
  below the 0.80 escalation threshold: 109/300 = 36.3% of documents
```

**One field in ten that the accountant is told not to check is wrong**, and the
0.75 bucket reaches a 77.8% error rate.

**0.85 is an arbitrary line on an uncalibrated score.** It happens to sit
between the 0.75 and 0.90 constants, so in practice it means "label match or
registry hit versus everything else". The observed error rate above it is
**5.45% in steady state and 9.62% cold — one wrong value in every 10 to 18 the
accountant is told not to check.**
Every downstream claim about review workload rests on that line, including the
"~13% of correct fields flagged" figure in `README.md:118-119` (I measure 13.1%,
which reproduces).

The escalation threshold is a *different* number — `llm_escalation_threshold =
0.80` (`config.py:85`) — which contradicts `README.md:131-133` ("The threshold is
0.85 in the backend, the review queue and the UI colour coding — one number").
There are two numbers.

---

## 7. The registry result is an oracle

The 82.1% row is produced with `--registry`, and `build_registry()`
(`scripts/eval_extraction.py:137-143`) seeds the counterparty registry from
`known_parties()` — which is the corpus's own ground-truth name table, in all
three scripts, for every party.

The effect on the two fields it touches, at 2% noise, 200 documents:

| Field | Without registry | With registry |
|---|---|---|
| `vendor_name` | 45.5% | 72.5% |
| `buyer_name` | 52.5% | 82.0% |

`apply_known_parties` (`templates.py:141-146`) replaces the extracted name with
the stored one whenever similarity ≥ 0.75 and sets confidence to 0.90 — above
the review threshold. In the harness the stored one is the answer key. The
measurement is therefore: *given the correct name in a table indexed by TIN, can
we look it up?*

This is not fraudulent — it genuinely models a customer who has confirmed a
supplier before, which is the steady state the product is designed for. But it
is **unfalsifiable as stated**: the 3.7% silent-error figure that the README
calls the commercially decisive metric is produced with the answer key in the
loop for 2 of the 10 scored fields.

The unmodelled risk in the same mechanism: repair is keyed on a STIR with no
integrity check (F-06). A TIN damaged into a *different* registered supplier's
TIN, where the names happen to be 75% similar, rewrites the supplier name to the
wrong company at confidence 0.90 and files it under that company's 1C
identifier. The harness cannot show this because its TINs are 100,000 apart.

---

## 8. Verdict: what would have to be true for these numbers to survive

For the reported 82.1% / 3.7% to describe a real customer's documents, all five
of the following would have to hold:

1. **Their suppliers' invoices use label spellings already in `lexicon.py`.**
   The measurement exercises 27% of that vocabulary; the other 73% is untested
   and the space of real spellings is larger than either.
2. **Their documents are born-digital PDFs, or scans clean enough that OCR
   damage is per-character rather than structural.** The noise model contains no
   line drops, no column merges and no reading-order errors, and the extractor's
   recovery paths depend on structure surviving.
3. **They have already confirmed every supplier on the invoice at least once.**
   Without the registry the same corpus scores 76.3% with a 6.45% silent error
   rate — nearly twice the headline.
4. **Their supplier STIRs are read correctly**, because there is no checksum to
   catch it and a wrong-but-valid STIR is both silent and load-bearing for the
   1C counterparty identity.
5. **They never process a credit note, a foreign-currency invoice, or a
   VAT-exempt supplier**, all three of which are wrong today (F-01, F-02, F-21).

Conditions 1–3 describe a plausible steady state after months of use. Conditions
4–5 are defects, not measurement caveats.

The honest summary of what has been demonstrated: **a deterministic extractor
that handles the layouts, scripts and number formats it was written for, plus a
substantial and genuinely surprising amount of layout variation it was not
(95% on the adversarial corpus), with an uncalibrated confidence score and three
arithmetic defects on document types the corpus does not contain.** The
README's own warning at lines 107-112 is correct and should be believed; this
audit's addition is that it does not go far enough on the registry row, the
line-item accuracy, and calibration.

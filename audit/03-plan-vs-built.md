# Workstream 4 — Does the built product match the plan it claims to implement?

`README.md:197-201` asserts: *"**Built and verified:** the entire Phase 2 MVP
feature list from deep-dive §5 — batch upload, multi-script OCR, invoice
extraction, human review UI, 1C export, correction feedback loop, authentication
with company workspaces, usage dashboard."*

Tested item by item against `03-deep-dive.md` §5 and `04-execution-plan.md`
Phase 2.

**Honest count: 5 of the 8 MVP features are built in full and 3 are partial. Of
the 8 "done criteria" attached to them, 1 is met, 3 cannot be met without real
customers, and 4 are unmet for reasons entirely inside the codebase** — line
items are not editable, template learning is dead code, there is no password
reset, and two of the dashboard's numbers are wrong.

The assertion "built and verified" is largely right about "built" and wrong about
"verified".

---

## 1. Deep-dive §5 MVP features against their own done criteria

| Feature | Built? | Done criterion (`03-deep-dive.md:222-229`) | Criterion met? | Evidence |
|---|---|---|---|---|
| Document upload | **Yes** | drag-drop or click; PDF/JPG/PNG; ≤10 MB each; batch ≤20 | **Met** | `web/app/(app)/upload/page.tsx:49` `onDrop`, `:73-74` `multiple` + `accept`; `documents.py:63-93`; probe U6 rejects >10 MB; batch of 20 accepted in 829 ms |
| Invoice extraction | **Yes** | 90%+ accuracy on top 10 templates, **50 real documents each** | **Not met — 0 real documents exist** | 100% on self-matched synthetic text; 95% on the audit's 20 adversarial documents; F-10, F-11 |
| OCR multi-script | **Yes** | correct extraction regardless of script, **tested on 100 mixed-script documents** | **Partly — 100 synthetic, 0 real** | `script_detect.py` classifies per block; harness `mixed` style scored 82.2% at 2% noise, n=59 |
| Human review UI | **Partial** | *all* extracted fields shown side-by-side, **inline editing works** | **Not met for line items** | 11 header fields editable (`documents/[id]/page.tsx:257-268`); line items render as static `<td>` (`:288-298`) and `line_items` is never sent on save (`:88`). F-08 |
| 1C export | **Yes** | imports into 1C without modification, **tested on 3 customer installations** | **Not met — 0 installations** | CommerceML 2.08 writer + self-check (`export_1c.py`); no XSD in repo; conformance UNVERIFIED (F-27); README:212-214 says so honestly |
| Correction feedback loop | **Partial** | **after 5 corrections on a vendor, accuracy measurably improves** on the next document | **Not met** | Corrections are stored and versioned correctly (`pipeline.py:259-289`). Layout hints are recorded and **never read** — `template_hints_for` is dead code (F-07). Counterparty name repair *does* work and *does* improve results (F-11 measures it) |
| Authentication + workspaces | **Partial** | **secure auth with password reset**; admin invites team | **Not met — no password reset** | Register/login/refresh/roles/invite all present (`auth.py`); `grep -rni "password.\{0,3\}reset\|forgot"` returns nothing (F-30) |
| Usage dashboard | **Yes** | loads in <2 s; **data is accurate**; updates real-time | **Not met — two metrics are wrong** | Loads in 19 ms. `correction_rate` = corrections-per-document, can exceed 1.0 (F-09). `minutes_saved` counts uploads, not confirmations (F-26) |

---

## 2. Execution-plan Phase 2 deliverables

Finer-grained list from `04-execution-plan.md`. Counting the 33 named
deliverables in sections 2.1-2.6 (2.7's five items are customer-dependent
success criteria, not deliverables): **24 shipped in full, 6 partial, 3
absent.**

### 2.1 Backend foundation (7/7)
FastAPI scaffold with config and structured logging ✓ · PostgreSQL schema for
users/companies/documents/extractions/corrections ✓ (`models.py`, plus
`ocr_results`, `vendor_templates`, `export_logs`) · upload endpoint with S3 or
MinIO ✓ (`S3Storage`, `storage.py:87-124`; local is the default) · Celery + Redis
✓ (`workers/tasks.py`, with `acks_late`, `prefetch_multiplier=1`, retries) ·
JWT email/password auth ✓ · Docker Compose ✓ · GitHub Actions lint/test/build ✓.
All locked tech decisions honoured (Python 3.11, FastAPI, PostgreSQL 15 +
SQLAlchemy, Alembic, pytest, Pydantic v2).

### 2.2 OCR pipeline (6/6 deliverables; the accuracy target is unmeasured)
Preprocessing ✓ — deskew by projection profile, autocontrast, median filter,
upscaling (`preprocess.py`), implemented with Pillow + numpy rather than the
specified OpenCV, which is a reasonable substitution · script detection per
block ✓ (`script_detect.py`, Uzbek Cyrillic distinguished from Russian by
ў/қ/ғ/ҳ) · Google Cloud Vision integration ✓ (`ocr/google_vision.py`) · block
segmentation and ordering ✓ · OCR caching by document hash ✓ (`pipeline.py:103-130`,
tenant-scoped) · raw OCR stored beside the extraction ✓.
**Not met:** the accuracy target — "95%+ character-level on 200+ DPI scans, 85%+
on phone captures" — is unmeasured, because no image has ever been OCR'd by this
codebase outside a synthetic PDF text layer.

### 2.3 NLP / field extraction (5/6)
Extraction schema ✓ (all 8 specified fields plus 5 more) · per-field confidence ✓
(uncalibrated — F-15) · validation rules ✓ (TIN format, totals arithmetic,
line-item sum, VAT rate, date plausibility, script corruption, magnitude) ·
low-confidence fallback to human review rather than guessing ✓ · GPT-4o-mini
prompt engineering ✓ (`llm.py`, temperature 0, few-shot, JSON mode).
**Not met:** "template matching: after 10+ documents from same vendor, learn field
positions and switch to rule-based extraction" — F-07.

**Deviation worth crediting.** The plan specified LLM-first with rules as a later
optimisation; the build inverted it to rules-first with LLM escalation
(`extract/registry.py:34-54`). That is a better design for this product —
deterministic, free, and reproducible for a reviewer who will not tolerate two
different answers for one invoice — and it is the single strongest engineering
judgement in the repository.

### 2.4 1C integration (1 full, 2 partial, 2 absent of 5)
- "XML export generator for 1C:Enterprise 8.3 Buxgalteriya" — **✓**. CommerceML
  2.08 writer with stable UUID5 identifiers (F-06 notwithstanding) and OKEI unit
  codes (`export_1c.py:42-56`), plus a self-check.
- "Mapping layer: extracted fields to 1C **chart of accounts**, configurable per
  customer" — **partial**. `Company.onec_config` exists and is passed to the
  exporter (`exports.py:67,86`), but it is consumed only for
  `organization_name`, `organization_tin`, `operation` and `fallback_line_name`.
  No account code appears anywhere in `export_1c.py`; the model's own docstring
  (`models.py:98-100`) promises "chart-of-accounts codes" that nothing reads.
- "Support for *Postupleniye tovarov i uslug*" — **partial**. The default
  `ХозОперация` is `"Счет на оплату"` (invoice for payment), a different 1C
  document type; the goods-receipt type is reachable only by setting
  `onec_config["operation"]` by hand, and nothing in the UI or the runbook says
  to.
- "Export validation: generated XML passes 1C import without errors" — **absent**
  (self-check only; F-27).
- "Testing on 3 different 1C installations" — **absent**, and explicitly out of
  software's reach; `README.md:210-214` says so.

### 2.6 Web interface (5 full, 4 partial of 9)
**Full:** processing queue view ✓ · green/amber/red confidence indicators ✓
(threshold 0.85 shared with the backend, `web/lib/format.ts:69-73`) · 1C export
button ✓ · correction submission ✓ · dashboard ✓.

**Partial:** upload page — drag-drop and batch ✓
(`upload/page.tsx:49,73-74`), **progress indicator absent** · review page —
side-by-side ✓, inline editing of header fields ✓, **line items read-only**
(F-08) · auth flows — login, register and invite ✓, **password reset absent**
(F-30) · company settings — name and 1C mapping ✓, **logo absent**.

The UX principles hold up: no English anywhere in `i18n.ts`, and the three-click
workflow is real — 2 clicks to confirm an unchanged document plus 1 to export a
batch (`probe_flow_timing.py`).
**Unverified:** "works on 1366×768" — the layout uses Tailwind `lg:grid-cols-2`
so it degrades to a single column below 1024 px, but I ran no browser at that
resolution.

### 2.7 Beta testing (0/5)
None of it. 3+ active customers, 85% on their real invoices, <30 s processing on
their documents, export working on their 1C, no critical bugs — all require
customers. Processing time is the one item with a proxy measurement: **median
30 ms, max 131 ms** over 20 documents through the PDF text layer
(`audit/adversarial/probe_flow_timing.py`), three orders of magnitude inside the
30-second target. That number will not survive contact with Google Vision or
Tesseract on a real scan, which are network- and CPU-bound respectively.

---

## 3. The deliberately-out-of-scope list

`README.md:202-204` names seven features as deliberately excluded. The audit
question is whether they are genuinely absent rather than half-present and
broken, which would be worse.

| Excluded feature | Status | Evidence |
|---|---|---|
| Mobile app / camera capture | **Genuinely absent** | No React Native, no camera code |
| Contract extraction | **Absent, with a stub that is harmless** | `lexicon.DOCUMENT_TYPE_MARKERS` classifies `contract`, and `detect_document_type` will label one. No contract fields are extracted; the invoice schema is applied regardless |
| Waybill (TTN) extraction | **Same as above** | `waybill` marker exists; no waybill-specific extraction |
| Tax-form filing | **Genuinely absent** | No Tax Committee integration anywhere |
| Multi-company / accounting-firm mode | **Genuinely absent** | One `company_id` per user, enforced everywhere (probe_tenancy, 18/18) |
| Public API | **Present but undocumented as a product** | The REST API is fully functional and `/docs` is served publicly (`main.py:60`). This matches the plan's "build the API but don't document/sell it" |
| On-premise packaging | **Effectively present** | `docker compose` plus posture B in `docs/data-residency.md` is on-premise in all but name — the Docker image ships the Uzbek Tesseract packs specifically so `pdf_text,tesseract` + `rules` runs with no outbound calls |

**The two half-present items are the document-type markers.** A user who uploads
a `shartnoma` gets `doc_type: contract` and an invoice-shaped extraction full of
nulls, with no message saying "this is not an invoice". That is the "half-present
and broken" pattern the audit asks about, at low severity: the fields come back
empty and flagged rather than wrong. Worth one line of UI copy.

---

## 4. Gate status

| Gate | Requirement | Status |
|---|---|---|
| G1 (Week 2) | 10+ of 15 interviews validate the hypotheses | **Not started.** `README.md:209` says so. `06-executive-summary.md` claims 30+ interviews were conducted — see F-12 |
| G2 (Week 4) | 3+ signed LOIs at $75/month | **Not started.** `docs/loi-template.md` exists; no signed LOI |
| **G3 (Week 12)** | **85%+ accuracy on beta customer documents, 3+ active beta users** | **UNMEASURED, and currently unmeasurable** |
| G4 | (not present in the plan's gate table) | — |
| G5 (Month 9) | 50+ customers, $6K+ MRR | Not applicable yet |
| G6 (Month 12) | 100+ customers, $15K+ MRR, PMF metrics | Not applicable yet |

### G3 is unmeasured, and two things block measuring it

1. **There are no real documents.** Every invoice in this repository is generated
   by `app/testing/corpus.py`. `README.md:215` states this plainly.
2. **The production instrument the runbook points at is broken.**
   `docs/pilot-runbook.md:126` says "`correction_rate` from the dashboard is your
   real accuracy". It is corrections-per-document, unbounded above 1.0, and
   measured at **4.0** in a three-document test (F-09). There is no path from
   that number to "85%".

### The minimum viable experiment that would measure G3

Specified concretely, because "get real documents" is not an experiment.

**Corpus.** **300 invoices from 15 distinct suppliers across 3 customers**
(100 per customer, 20 suppliers minimum in total). Rationale: the binomial
95% confidence interval on a single accuracy estimate from 300 documents × 10
fields = 3,000 field observations is ±1.3 percentage points at p≈0.85 — tight
enough to call 85% against 80%. Fewer than 3 customers and you measure one
company's supplier mix, not the market; fewer than 15 suppliers and you measure
a handful of print templates. Include, deliberately: at least 10 documents per
customer that are *photographs* rather than scans, at least 5 credit notes, and
at least 20 documents older than January 2023 (the 15% VAT period).

**Labelling.** By **two people independently**, neither of them the engineer who
wrote the extractor: the customer's own accountant (who knows what the document
says) and one hired bookkeeper (who provides the disagreement signal).
Disagreements adjudicated against the paper. Budget ~25 hours total at the
plan's own $10-15/hour interview rate — call it **$300**.

**Metric.** Report four numbers, not one:
- field accuracy over the 10 scored fields (the G3 number);
- **silent error rate** — wrong and ≥0.85 — which is the one that decides
  whether the product is safe to sell;
- line-item row accuracy, which the current README omits entirely;
- median accountant seconds per document, measured with a stopwatch, because
  that is what the value proposition rests on (see
  [04-financial-recheck.md](04-financial-recheck.md)).

**Cost and duration.** Roughly **$300 and two weeks**, most of it the founder's
time collecting documents. It is the cheapest high-information action available
and it should precede every other item in
[05-next-90-days.md](05-next-90-days.md) except the three P0 fixes.

**Prerequisite.** Fix F-09 first, or the experiment produces a number that cannot
be compared to the gate.

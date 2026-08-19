# The next 90 days

Ordered. Each item names the owner type, the effort, and the decision it
unblocks. Nothing here is a feature request; every item either removes a way the
product produces a wrong number, or buys information that changes what to build.

**Owner types:** `FOUNDER` (only the founder can do it) · `BACKEND` ·
`FRONTEND` · `WRITING` (30 minutes with a text editor).

---

## Week 1 — stop shipping wrong numbers, and stop overstating the record

These are not negotiable and none of them takes more than a day.

| # | Do | Owner | Effort | Unblocks |
|---|---|---|---|---|
| 1 | **F-03** — delete the default `HUJJAT_SECRET_KEY` from `docker-compose.yml` so the container refuses to start without one; run `validate_production_settings()` in every environment except `test`; set `HUJJAT_ENVIRONMENT=prod` in `.env.example` and in the runbook | BACKEND | 2 h | Any deployment that touches a real customer's data |
| 2 | **F-01** — remove `-` from `_VALUE_SEPARATORS`; add credit-note handling to `validate.py` and the export | BACKEND | 1 d | Processing a single month-end return correctly |
| 3 | **F-02 + F-04** — scan the whole document for a currency token, drop the unfound-currency confidence below 0.85, and refuse to export a non-UZS document without a reviewer-supplied `Курс` | BACKEND | 4 h | Any customer with an import or IT supplier |
| 4 | **F-12** — rewrite the Traction paragraph of `06-executive-summary.md` to state pre-validation status honestly; fix the "0% employee income tax" line (F-32) | WRITING | 30 min | Every investor conversation. Cheapest item here and the most expensive to be caught on |
| 5 | **F-16 + F-11 + F-17** — re-run the harness and paste the real numbers into the README; publish the cold-start (no-registry) row beside the steady-state row; add line-item row accuracy to the table; correct "only OCR text is sent to any cloud API" to name Google Vision | WRITING | 2 h | The README surviving a technical diligence read |
| 6 | **F-09** — fix `correction_rate` to report `documents_with_corrections / confirmed`, and add `fields_corrected / fields_extracted` as a separate figure | BACKEND | 2 h | **Item 8. Do this before collecting a single real document** — otherwise the G3 experiment produces a number that cannot be compared to the gate |

`backend/tests/test_audit_p0_regressions.py` currently fails three tests on
purpose. Items 2 and 3 make them pass; delete the fourth (`..._is_currently_silent`)
with them.

---

## Weeks 2-3 — buy the two pieces of information that decide the roadmap

Run these **in parallel**. They are the only items in this document with the
power to change what the company is.

| # | Do | Owner | Effort | Unblocks |
|---|---|---|---|---|
| 7 | **Establish whether the e-invoice data can be read directly.** One week: can a third party, with the taxpayer's consent and credentials, pull structured `elektron hisob-faktura` records from SoliqOnline or an authorised operator via API? What does it cost, what authorisation is needed, who already does it? Talk to two 1C franchisees and one e-invoicing operator | FOUNDER | 1 wk | **Whether this is a document-AI company or an accounting-integration company.** See [06-strategic-verdict.md §5](06-strategic-verdict.md). Nobody has asked this question and it precedes every further extraction investment |
| 8 | **Measure gate G3.** 300 real invoices, 15+ distinct suppliers, 3 prospective customers, dual-labelled by the customer's accountant and one hired bookkeeper. Report field accuracy, **silent error rate**, line-item row accuracy, and **median accountant seconds per document, timed with a stopwatch**. Full protocol in [03-plan-vs-built.md §4](03-plan-vs-built.md) | FOUNDER | 2 wk, ~$300 | G3, and the review-time input the financial model is missing. Break-even is **7.5 minutes/document** ([04-financial-recheck.md §2](04-financial-recheck.md)) |
| 9 | While collecting for item 8: add the Russified Uzbek Cyrillic label variants (`ккс`, `улчов`, `жами ккс билан`, `ракам`, `сумма`) to `lexicon.py` with tests — real OCR emits Russian К/У/Г/Х for қ/ў/ғ/ҳ constantly and the lexicon has no fallback (**F-34**) | BACKEND | 2 h | Every Uzbek Cyrillic document that has been through a real scanner |

**If item 7 comes back "yes, the API is readable"**, stop and re-plan before
week 4. Roughly half this codebase — export, tenancy, review UI, validation —
transfers unchanged; the OCR chain does not.

---

## Weeks 4-6 — make the review screen worth an accountant's trust

Everything here is conditioned on item 8 saying the accuracy is workable. Ordered
by how much reviewer time each one saves.

| # | Do | Owner | Effort | Unblocks |
|---|---|---|---|---|
| 10 | **F-08** — make the line-item table editable and send `line_items` on review. 48% of rows are wrong under noise and none can be corrected in the product today | FRONTEND | 1-2 d | The MVP done-criterion "inline editing works"; and every row correction that currently happens by hand in 1C, outside the product, uncounted |
| 11 | **F-05** — re-run `validate_extraction` on human-edited values, store the fresh report, surface the errors before the document is confirmed | BACKEND | 4 h | The safety story applying to the moment a human touches the data |
| 12 | **F-22** — render `raw_text` under each field and translate `source` into a sentence per locale. The evidence trail exists in the payload and is currently a hover tooltip in English | FRONTEND | 1 d | Deep-dive risk #6 — accountants distrusting automated tax-critical data |
| 13 | **F-20** — add a per-line arithmetic check (`quantity × price == amount`) to `validate.py` that names the row, and show per-row confidence in the table | BACKEND + FRONTEND | 4 h | Do it with item 10 |
| 14 | **F-23 + F-24 + F-25** — call `/auth/refresh` before expiry instead of logging the user out mid-batch; render the `problems` list when an export is blocked; map backend error codes to the three locales | FRONTEND | 1 d | The three failure states an accountant will actually hit |
| 15 | **F-26** — `minutes_saved` should count confirmed documents, not uploads | BACKEND | 15 min | The number the customer shows their director at renewal |

---

## Weeks 6-9 — make the data trustworthy where it feeds 1C

| # | Do | Owner | Effort | Unblocks |
|---|---|---|---|---|
| 16 | **F-06** — source the Uzbek STIR check-digit algorithm from the Tax Committee or a 1C franchisee and implement it. Failing that, cross-check the extracted STIR against the extracted name via the company registry and flag disagreements; never let a first-time registry repair push confidence above 0.85 | FOUNDER + BACKEND | 2 d + research | The counterparty identity the whole 1C integration is keyed on. 13 of 200 buyer STIRs are silently wrong under 2% noise |
| 17 | **F-27** — get the CommerceML XSD from the 1C franchisee, validate the export against it in CI, and settle the UTF-8 / Windows-1251 question on a live 1C:Buxgalteriya 8.3. Confirm `oʻ`/`gʻ` (U+02BB) survive the round trip | FOUNDER + BACKEND | 1 d once the partner exists | The claim "1C export works", which no code in this repository can establish |
| 18 | **F-13** — TLS-terminating reverse proxy in compose; remove the `5432:5432` mapping; `pg_dump` plus volume snapshot in the runbook, with a **restore drill actually performed once** | BACKEND | 1 d | Holding a customer's records under a five-year retention obligation |
| 19 | **F-29** — rate-limit `/login` by IP and email; call `verify_password` against a dummy hash on the miss path; add a Redis-backed `jti` denylist so logout and revocation mean something | BACKEND | 1 d | The security questionnaire an accounting firm will send |
| 20 | **F-19** — sniff magic bytes on upload and reject on mismatch; serve stored files as `attachment` with `X-Content-Type-Options: nosniff` | BACKEND | 4 h | Storage integrity; defence in depth |
| 21 | **F-15** — fit the eight confidence priors against the harness's observed outcomes, or at minimum drop `CONF_PATTERN` (0.75) below the review threshold. It currently has a **69% error rate**, worse than the 0.60 and 0.65 buckets | BACKEND | 1 d | Review queues ordered by risk rather than by provenance |
| 22 | **F-18** — wrap the document text in an explicit delimiter in the LLM prompt and restate in the system prompt that its contents are data. Keep `CONF_LLM` below 0.85 | BACKEND | 1 h | A supplier being unable to steer what the reviewer sees |
| 23 | **F-31** — add `storage_writable`, `queue_depth`, `last_processed_at` and a build SHA to `/ready` | BACKEND | 4 h | Anyone being able to tell from outside that extraction has degraded |

---

## Weeks 9-12 — decide, then close the plan's own gaps

| # | Do | Owner | Effort | Unblocks |
|---|---|---|---|---|
| 24 | **F-07** — either wire `template_hints_for` into `pipeline._run_extraction_stage` and have the extractor try hinted labels first, or delete it and remove `template_active` from the dashboard. **Do not leave it as it is**: it is reported to customers as working | BACKEND | 2 d to wire / 1 h to remove | The MVP criterion "after 5 corrections accuracy measurably improves", and the honesty of the dashboard |
| 25 | **F-30** — password reset | BACKEND + FRONTEND | 1 d | The last unmet MVP done-criterion |
| 26 | Show a message when `doc_type != "invoice"` instead of returning an invoice-shaped extraction full of nulls | FRONTEND | 1 h | The one "half-present and broken" behaviour in the out-of-scope list |
| 27 | **Rewrite the moat section** of `03-deep-dive.md` around the 1C:Franchisee channel rather than the correction corpus, with the correction corpus described as a cost curve. Reasoning in [06-strategic-verdict.md §4](06-strategic-verdict.md) | WRITING | 2 h | The defensibility answer surviving an investor who knows the market |
| 28 | **Reconcile the numbers across the four planning documents** — gross margin (four figures), Month-12 MRR vs the ask, pricing tiers vs the summary, COGS per page vs the P&L. Table in [04-financial-recheck.md §5](04-financial-recheck.md) | WRITING | 2 h | Diligence |

---

## Stop doing

- **Stop reporting the clean-corpus accuracy as an accuracy figure.** It is a
  regression baseline against a vocabulary copied from the extractor. Keep the
  CI gate — it catches catastrophic breaks — but stop describing it as an
  accuracy gate in the README.
- **Stop quoting LTV/CAC of 40:1.** It cannot fall below 3:1 unless churn hits
  50%/month or CAC rises 13.5×. Quoting it signals only that the denominator is
  small. Quote net adds per month and payback, which are the numbers that bind.
- **Stop adding extractable document types** (waybills, contracts, acts) until
  item 7 has answered whether extraction is the right input at all.
- **Stop treating the confidence number as calibrated** in any customer-facing
  copy or any internal decision, until item 21 is done.
- **Stop building anything at all until items 1-6 are merged.** Three P0 defects
  currently put wrong money values into an export file with no flag.

---

## The single decision this plan is built around

Item 7 and item 8 run in the same two weeks and answer two different questions:

- Item 8 answers *"is the extraction good enough on real documents?"*
- Item 7 answers *"does anyone still need extraction?"*

The second is the larger question and it costs one week. Everything after week 3
in this plan assumes the answer to item 7 is "the e-invoice data is not readily
readable by a third party, so extraction remains the way in". If that assumption
is wrong, come back to this document and start again from a different premise —
with roughly half of this codebase still useful.

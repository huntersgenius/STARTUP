# Findings

Sorted by severity. Every finding carries `path:line` evidence and a command
that reproduces it. Claim types: **VERIFIED** (I reproduced it),
**CONTRADICTED** (the code or a run says otherwise than the claim),
**UNFALSIFIABLE** (structured so it cannot fail), **UNVERIFIED** (I could not
establish it from this repository — stated as such, not guessed).

All commands run from `backend/` with `.venv` built from `requirements-dev.txt`.

Baseline state of the repository as found: **136 tests pass, `ruff check` clean,
`npm run typecheck && npm run lint && npm run build` all clean, 80% backend line
coverage.** Those claims in `README.md:156-161` are VERIFIED.

---

## P0 — a wrong number reaches a tax filing, or data crosses a tenant boundary

### F-01 — Credit notes lose their minus sign, silently
`WS2` · **CONTRADICTED**

`_VALUE_SEPARATORS` at `backend/app/services/extract/rules.py:68` is
`" \t:=—–-№#"`. `scan_labels` strips those characters from both ends of every
label's value at `backend/app/services/extract/rules.py:155`. The hyphen in that
set is a leading minus sign.

On a `qaytarma hisob-faktura` (credit note / return), all three totals are
printed negative, so all three lose the sign together. The document then
balances: 3 750 000 + 450 000 = 4 200 000. `_check_totals_arithmetic`
(`validate.py:147-176`) passes, no confidence is capped, and every field stays at
0.95.

```
$ .venv/bin/python /home/user/STARTUP/audit/adversarial/probe_money.py
  [FAIL] M2 credit note total stays negative when all three lines lose the sign
         total=4200000.00 min_conf=0.95 balanced=True errors=0 warnings=0
         SILENT — sign flip reaches 1C with no flag
$ .venv/bin/python -m pytest tests/test_audit_p0_regressions.py -q     # 3 failed
```

**Consequence.** A return of goods posts to 1C as a sale of the same value. The
supplier's output VAT is overstated by twice the credit note's VAT — 900 000
soʻm on this example. Nothing on screen or in the export tells anyone. Credit
notes are routine month-end traffic, not an edge case.

**Argument that it is not a problem:** the export self-check
(`export_1c.py:308-364`) would reject the file if the numbers did not reconcile.
**Why it still is:** they *do* reconcile — that is precisely the failure. The
self-check verifies internal consistency, and a uniformly sign-flipped document
is internally consistent. It is also the one class of document where the amount
is wrong in the direction that costs the customer money with the tax authority
rather than saving it.

**Fix.** Remove `-` from `_VALUE_SEPARATORS` and strip it explicitly only where
a label is separated by a dash rather than a colon; add `negative_total` and
`credit_note` handling to `validate.py` and to `export_1c.build_export_document`
so the CommerceML `ХозОперация` reflects a return. **Effort: 1 day including
tests.**

---

### F-02 — A USD invoice is classified as UZS at confidence 0.90
`WS2` · **CONTRADICTED**

`_apply_currency` (`backend/app/services/extract/rules.py:610-625`) scans only
the **last 15 lines** of the document for a currency token. Uzbek and Russian
invoices print `Валюта: USD` in the header block. When the totals lines end in
`USD` the code finds it, but when they do not — or when the trailing signature
block dominates the window — it falls through to `context.default_currency`,
which is `UZS`, and assigns confidence 0.90. That is above the 0.85 review
threshold.

```
$ .venv/bin/python /home/user/STARTUP/audit/adversarial/run_adversarial.py --verbose
  A12 currency: expected 'USD', got 'UZS'  [SILENT conf=0.90]
```

**Consequence.** A 10 080 USD invoice is exported with `<Валюта>UZS</Валюта>`
and `<Сумма>10080.00</Сумма>`. At the August 2026 rate that is roughly a
127 000 000 soʻm understatement of a single purchase, and it is the only field
in the schema where being wrong changes the amount by three orders of magnitude.

**Argument that it is not a problem:** most invoices in this segment are UZS, so
the default is right almost always. **Why it still is:** "almost always right,
silently catastrophic when wrong" is the definition of the silent error the
product exists to prevent. A default that is *asserted* at 0.90 confidence
rather than flagged is the wrong design; a default the system has no evidence for
should carry `CONF_DERIVED` at most.

**Fix.** Scan the whole document for a currency token, not the tail; when no
token is found anywhere, emit `UZS` at a confidence below the review threshold so
it reaches a human once. **Effort: 2 hours including tests.**

---

### F-03 — The documented deployment ships a publicly known JWT signing key, and the guard against it is disabled by the same file
`WS3` · **CONTRADICTED**

`docker-compose.yml:44` sets
`HUJJAT_SECRET_KEY: ${HUJJAT_SECRET_KEY:-change-me-before-any-real-customer}`
and `docker-compose.yml:41` sets `HUJJAT_ENVIRONMENT: ${HUJJAT_ENVIRONMENT:-dev}`.
`Settings.validate_production_settings` (`backend/app/core/config.py:125-138`)
returns immediately unless `environment == "prod"`, so the startup check that
exists specifically to catch an unset key never runs. `.env.example:8` also
pins `HUJJAT_ENVIRONMENT=dev`, and `docs/pilot-runbook.md:14-18` — the file the
founder follows on day one — copies `.env.example` and never sets it to `prod`.

Anyone who has read this public repository can mint a valid session:

```
$ .venv/bin/python /home/user/STARTUP/audit/adversarial/probe_ops.py
  [FAIL] O1 the compose default secret cannot be used to forge a session
         GET /auth/me -> 200 as victim-3c98ffb6@example.uz (company 1);
         documents listed: 1; dashboard total: 1
  [FAIL] O2 startup refuses to serve with the published default key
         environment='dev'; validate_production_settings() -> []
```

No password, no stolen token, no account: a token signed with the string in
`docker-compose.yml` and `"sub": "1"` returns the first tenant's identity,
document list, dashboard and — through `/exports/commerceml` — every invoice
they have ever processed.

**Consequence.** Total compromise of every customer's supplier list, invoice
values and STIRs on any pilot deployment where the founder forgot one line of a
`.env` file. For a company whose entire product is "accounting firms trust us
with other companies' financial records", this is the failure that ends it.

**Argument that it is not a problem:** `docs/pilot-runbook.md:16` explicitly
says "set `HUJJAT_SECRET_KEY` to a real random value", so a careful operator is
safe. **Why it still is:** the codebase already recognises this risk and built a
guard for it; the guard is inert in every configuration the repository ships or
documents. A safety net that only works when you did not need it is not a safety
net. The cost of being wrong is the whole company, and the fix is three lines.

**Fix.** Remove the default value entirely so the container refuses to start
without `HUJJAT_SECRET_KEY`; run `validate_production_settings()` in every
environment except `test`; set `HUJJAT_ENVIRONMENT=prod` in `.env.example` and
in the runbook. **Effort: 2 hours.**

---

## P1 — blocks the first paying pilot, or invalidates a claim made to investors

### F-04 — Every export declares an exchange rate of 1
`WS2` · **CONTRADICTED**

`backend/app/services/export_1c.py:231` writes `_sub(element, "Курс", "1")`
unconditionally, while line 230 writes whatever currency the extraction found.

```
  [FAIL] M4b non-UZS export does not hard-code <Курс>1</Курс>
         Валюта=USD Курс=1 Сумма=10080.00
```

**Consequence.** A document that *is* correctly identified as USD still tells 1C
that one dollar equals one soʻm. Combined with F-02 there is no path by which a
foreign-currency invoice posts correctly. Note that the precise behaviour of
1C:Buxgalteriya 8.3 on `Курс=1` with a non-base `Валюта` is **UNVERIFIED** here
(see F-27); what is verified is that the file is internally wrong.

**Argument that it is not a problem:** the target segment invoices in soʻm.
**Why it still is:** import, logistics and IT resellers — three of the deep
dive's own example verticals — routinely receive USD invoices, and there is no
warning, no validation error and no UI affordance to fix the rate.

**Fix.** Add `exchange_rate` to `ExportDocument`, default `1` only when currency
is UZS, and refuse to export a non-UZS document without a rate the reviewer
supplied. **Effort: half a day.**

### F-05 — Human corrections are never re-validated, and carry the machine's stale validation report
`WS2` `WS4` · **CONTRADICTED**

`apply_review` (`backend/app/services/pipeline.py:267-282`) writes the reviewed
extraction with `validation=dict(extraction.validation or {})` — the machine's
report, copied verbatim — and `overall_confidence=1.0`. `validate_extraction` is
never called on the human's values.

```
  [FAIL] M10a a typo during human review is re-checked against the arithmetic
         stored total=45116344000.00 (document states 4511634400.00)
         totals_balance=True errors=0 overall_confidence=1.0
```

The accountant added a zero to the total. The stored record says the totals
balance and confidence is 100%, and the review screen renders that stale report
(`web/app/(app)/documents/[id]/page.tsx:178-190`).

**Consequence.** The product's entire safety argument is "validation catches
wrong numbers before they reach 1C". That argument is switched off at the exact
moment a human touches the data. In this instance the export self-check caught
it (`problems` non-empty, `/exports/commerceml` returns 422) — but only because
the mistyped field participates in a cross-check. A mistyped `vendor_tin`,
`invoice_date` or `invoice_number` is cross-checked by nothing and flows
straight through.

**Argument that it is not a problem:** a human typed it, so it is ground truth
by definition, and re-flagging it would be an infinite loop. **Why it still is:**
ground truth about *intent*, not about arithmetic. Re-running the checks and
showing "you typed a total that does not match subtotal + VAT" costs nothing and
loops only if the human insists — which is exactly the behaviour you want.

**Fix.** Call `validate_extraction` on the reviewed field set, store the fresh
report, and return the errors to the UI so the reviewer sees them before the
document is marked confirmed. **Effort: half a day.**

### F-06 — STIR has no integrity check, and the 1C counterparty identity is derived from it
`WS2` · **VERIFIED**

`is_valid_tin` (`backend/app/services/extract/parsers.py:272-273`) is
`len == 9 and isdigit`. `Counterparty.identifier`
(`backend/app/services/export_1c.py:72-77`) is `uuid5(namespace, f"party:{tin}")`.

```
  [FAIL] M7 STIR validation rejects at least some structurally impossible numbers
         accepted as valid: ['000000000', '123456789', '999999999', '301006798']
  [FAIL] M6b one wrong digit in the STIR does not create a second counterparty
         301006790 -> 96f3fe52…  301006798 -> 61141efc…  DIFFERENT
  [FAIL] M6c the same supplier keyed by name and by STIR resolves to one id
         name-keyed=5996b457…  tin-keyed=96f3fe52…  DIFFERENT
```

Measured frequency at 2% noise over 200 documents: **5 silent `vendor_tin`
errors and 13 silent `buyer_tin` errors** — one in every fifteen buyer STIRs is
wrong, confident, and load-bearing.

Two public sources state the Uzbek TIN is 8 digits plus a check digit
([TaxDo](https://taxdo.com/resources/global-tax-id-validation-guide/uzbekistan),
[LookupTax](https://lookuptax.com/docs/tax-identification-number/uzbekistan-tax-id-guide)),
which contradicts the code comment at `parsers.py:243-245` that "Uzbekistan
publishes no open checksum algorithm". Neither source publishes the algorithm,
so **the algorithm itself is UNVERIFIED** — but the code's premise that no check
digit exists is wrong, and that is a researchable gap rather than a settled fact.

**Consequence.** Three distinct 1C outcomes, all bad and all silent: a duplicate
supplier record created from a one-digit misread; the same supplier split across
two records when one invoice's STIR was unreadable; and — via the registry
repair at `templates.py:141-146` — a supplier *name* overwritten with a different
registered company's name at confidence 0.90 when a damaged TIN lands on another
known TIN and the names are 75% similar. The README calls the stable-identifier
scheme "the detail that decides whether a 1C integration is usable in practice"
(`README.md:143-147`); it is keyed on the one field with no integrity check.

**Argument that it is not a problem:** the human confirms every document before
export, and a wrong supplier name is visible on screen. **Why it still is:** a
*wrong but plausible* 9-digit number is not visible on screen — that is what
"silent" means — and the accountant is checking the name against the paper, not
the STIR digit by digit. The registry then repairs the name to match the wrong
TIN, actively removing the one cue a human might have caught.

**Fix.** (a) Source the STIR check digit from the Tax Committee or the 1C
franchisee and implement it; (b) failing that, cross-check the extracted STIR
against the extracted name via the company's own registry and flag any
disagreement; (c) never let a registry repair raise confidence above the review
threshold on its first occurrence for a given TIN. **Effort: 2 days for (b) and
(c); (a) depends on external research.**

### F-07 — Vendor template learning is collected, stored, surfaced in the UI, and never used
`WS4` · **CONTRADICTED**

`template_hints_for` (`backend/app/services/templates.py:254-264`) is defined and
never called. `ExtractionContext.template_hints`
(`backend/app/services/extract/base.py:201`) is never populated and never read by
any extractor.

```
$ grep -rn "template_hints" backend/app backend/tests backend/scripts
backend/app/services/extract/base.py:201:    template_hints: dict[str, Any] = ...
backend/app/services/templates.py:254:def template_hints_for(...)
```

Meanwhile `record_accepted_extraction` (`templates.py:216-227`) records which
labels worked per vendor, `is_active` flips at
`settings.template_learning_threshold = 5`, and the dashboard reports
`template_active` to the customer (`backend/app/api/routes/dashboard.py:93-94`).
`docs/pilot-runbook.md:88` tells the founder that "templates going active is the
product getting cheaper and more accurate on its own."

**Consequence.** The MVP done-criterion "After 5 corrections on same vendor
format, accuracy measurably improves on next document from that vendor"
(`03-deep-dive.md:225`) is not met — nothing changes after 5 corrections. The
deep dive's "80% inference cost reduction for repeat vendors" has no mechanism
behind it. The customer-facing dashboard reports a capability that does not
exist.

Note what *does* work: counterparty name canonicalisation (`apply_known_parties`)
is wired into the pipeline and demonstrably changes results. The two halves of
`templates.py` have very different status and the README describes them as one.

**Argument that it is not a problem:** the registry half delivers most of the
value and the hint half is a future optimisation. **Why it still is:** it is
reported to the customer as active today, and it is the mechanism cited to
investors as the cost curve. Either wire it up or stop showing `template_active`.

**Fix.** Populate `ExtractionContext.template_hints` in
`pipeline._run_extraction_stage` and have `RuleBasedExtractor` try the hinted
labels first; or delete the dead path and the dashboard field. **Effort: 2 days
to wire, 1 hour to remove.**

### F-08 — Line items cannot be corrected in the UI, and half of them are wrong under noise
`WS6` · **CONTRADICTED**

`web/app/(app)/documents/[id]/page.tsx:288-298` renders line items as static
`<td>` text. `save()` at line 88 sends `{ fields: edits, accept: true }` and
never sends `line_items`, although `ReviewRequest` and `pipeline.apply_review`
both accept them.

Measured line-item row accuracy at 2% noise: **52.2% (315/604)**.

**Consequence.** The data most likely to be wrong is the only data the reviewer
cannot fix. Those rows become `Товары/Товар` elements in the CommerceML file and
post as goods lines in 1C. The MVP done-criterion "Display extracted data in
editable form; user corrects errors before export … inline editing works"
(`03-deep-dive.md:224`) is not met for line items. Every wrong row is either
accepted into 1C or fixed by hand in 1C afterwards, which is the manual data
entry the product is sold to replace.

**Argument that it is not a problem:** the totals are what post to the ledger,
and the totals are checked. **Why it still is:** `export_1c._good_element` writes
every row into the file, and the export self-check requires
`goods_sum + VAT == total`, so wrong rows either block the export or reconcile to
a wrong total. Also, this is the feature the accountant *sees* is broken, which
costs trust disproportionately.

**Fix.** Make the line-item table editable and send `line_items` on review.
**Effort: 1-2 days.**

### F-09 — The dashboard metric the runbook calls "your real accuracy" is not an accuracy
`WS7` · **CONTRADICTED**

`backend/app/api/routes/dashboard.py:124-125` computes
`correction_rate = corrections_this_month / confirmed_this_month`.
`corrections_this_month` counts `Correction` rows — **one per changed field**
(`pipeline.py:259-265`) — while the denominator counts documents.

```
  [FAIL] O3 correction_rate is a rate
         correction_rate=4.0 after 3 documents with 4 corrected fields each
         (corrections_this_month=12, confirmed_this_month=3)
```

`docs/pilot-runbook.md:83` — "`correction_rate` — the honest accuracy number" —
and `:126` — "`correction_rate` from the dashboard is your real accuracy" — both
use it to judge gate G3's "85%+ accuracy on beta customer documents".

**Consequence.** The single instrument the plan specifies for the gate that
decides whether to launch commercially is unbounded above 1.0 and measures
corrections-per-document, not accuracy. A founder following the runbook literally
would read `4.0` and have no way to compare it to `85%`.

**Argument that it is not a problem:** a founder would notice a number above 1
and figure it out. **Why it still is:** G3 is the decision gate the entire Phase
2 spend is justified by; the measurement being wrong means the gate cannot be
passed or failed as written, and a smaller error (say 0.9 vs a true 0.4) would
not be noticed at all.

**Fix.** Report `documents_with_corrections / confirmed` and, separately,
`fields_corrected / fields_extracted`. The second is the number comparable to
G3's 85%. **Effort: 2 hours.**

### F-10 — The headline accuracy figure measures the corpus against a copy of itself
`WS1` · **UNFALSIFIABLE**

50 of the 51 label strings `app/testing/corpus.py:244-272` can print are present
verbatim in `app/services/extract/lexicon.py` after the parser's own folding.
138 of 190 lexicon entries are never printed by any synthetic document. 104 of
those 138 can be deleted with the CI gate still passing at 100%.

```
$ .venv/bin/python /home/user/STARTUP/audit/adversarial/lexicon_overlap.py
$ .venv/bin/python /home/user/STARTUP/audit/adversarial/ci_gate_mutation.py
  unmutated                                           100.0%  PASS
  after deleting every label the corpus never prints  100.0%  PASS   (104 of 138 deleted)
```

Full analysis in [02-accuracy-reality.md](02-accuracy-reality.md).

**Consequence.** The 100% figure is a regression baseline and nothing more —
which `README.md:107-112` says, to the authors' credit. What the README does not
say is that the same circularity limits how much the *noise* figures mean, since
they degrade the same self-matched vocabulary. **Effort to fix the measurement:
see F-35 and the 90-day plan; there is no code fix, only real documents.**

### F-11 — The 82.1% / 3.7% row is produced with the answer key in the loop
`WS1` · **UNFALSIFIABLE**

`build_registry()` (`backend/scripts/eval_extraction.py:137-143`) seeds the
counterparty registry from `known_parties()`, the corpus's ground-truth name
table, in all three scripts. `apply_known_parties` then replaces the extracted
name with the stored one at similarity ≥ 0.75, at confidence 0.90.

`vendor_name` 45.5% → 72.5%; `buyer_name` 52.5% → 82.0%. Two of ten scored
fields become a lookup keyed on the TIN.

**Consequence.** The single number the README nominates as commercially decisive
(3.7% silent errors) is not reproducible without the answer key. The
corresponding no-registry figure is **6.45%** — 1.8x worse — and that is the
number a first-week pilot customer would experience, before they have confirmed
any supplier.

**Argument that it is not a problem:** the registry models the real steady state
after a customer has confirmed each supplier once, which is genuinely how the
product will run. **Why it still is:** it should be labelled as a *steady-state*
figure with the cold-start figure printed beside it, because cold start is what
the first 30 days of every pilot look like — and cold start is when the customer
decides whether to keep paying.

**Fix.** Publish both rows. **Effort: 1 hour of README editing.**

### F-12 — The investor summary claims traction the plan lists as not started
`WS5` · **CONTRADICTED**

`06-executive-summary.md` states: *"Conducted 30+ interviews with chief
accountants confirming the pain and willingness to pay. Three companies
committed to paid pilots at MVP launch."*

Against that:
- `04-execution-plan.md:70` — "Target | 15 interviews completed" — listed as
  Phase 1.1 work to be done, with a $200 budget line at `:894`.
- `04-execution-plan.md:879` — gate G1, "10+ of 15 interviews validate core
  hypotheses", is an upcoming decision gate.
- `04-execution-plan.md:880` — gate G2, "3+ signed LOIs at $75/month", likewise.
- `README.md:209` — "**Cannot be done by software** … The 15 customer discovery
  interviews and gates G1/G2 (Phase 1.1, 1.5)".

The summary also doubles the plan's own interview target (30+ vs 15).

**Consequence.** This is the document that goes to IT Park Ventures, Sturgeon
Capital and Plug and Play. It asserts completed customer validation that the
repository's own planning documents and README say has not happened. A single
diligence question — "can we speak to two of the thirty?" — surfaces it.

**Argument that it is not a problem:** an executive summary is written in the
voice of the company at raise time, describing the state it will be in.
**Why it still is:** it is written in the past tense, it is inconsistent with
three other files in the same repository, and the repository is the artefact
being shown. Fix the tense or do the interviews.

**Fix.** Rewrite the Traction section to state pre-validation status honestly.
**Effort: 30 minutes.** (It is P1 because it is the cheapest fix in this
document and the most expensive one to be caught on.)

### F-13 — No TLS, no backups, no restore drill, and Postgres published on the host
`WS7` · **VERIFIED**

`docker-compose.yml:24-25` publishes `5432:5432` with
`POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:-hujjat-local-dev}`.
`docker-compose.yml` exposes `8000` and `3000` over plain HTTP with no reverse
proxy or TLS terminator. `docs/pilot-runbook.md` contains no backup step, no
restore drill and no TLS step; the only persistence is the named volumes
`postgres-data` and `documents`.

Bearer tokens are held in `localStorage` (`web/lib/api.ts:13-14, 33-36`) and sent
over that plain HTTP connection.

**Consequence.** Following the runbook literally on a VPS yields: an accountant's
tax documents transiting unencrypted; a session token any network observer can
lift; a Postgres port open to the internet with a password published in this
repository; and a five-year retention obligation (`docs/data-residency.md:61`)
resting on a single un-backed-up Docker volume.

**Argument that it is not a problem:** any competent operator adds Caddy or
nginx and a cron backup, and the runbook is written for a technical founder.
**Why it still is:** the runbook is otherwise specific down to the `curl`
commands, so its silence here reads as "not needed" rather than "left to you",
and the compose file actively publishes the database port rather than leaving it
internal.

**Fix.** Add a TLS-terminating reverse proxy service to compose; remove the
`5432` port mapping; add `pg_dump` + volume snapshot to the runbook with a
documented restore drill. **Effort: 1 day.**

### F-14 — Mandatory e-invoicing already covers the document population the product OCRs
`WS7` `WS8` · **VERIFIED (external)**

Uzbekistan has operated a **mandatory, real-time-clearance e-invoicing system
since 1 January 2020**, covering B2B, B2G and B2C, issued through the state
SoliqOnline platform in **JSON**, with a mandatory qualified electronic
signature. A risk-scoring layer over it entered pilot on 22 December 2025.
Sources:
[Pagero/Thomson Reuters country page](https://www.pagero.com/compliance/regulatory-updates/uzbekistan),
[EDICOM](https://edicomgroup.com/electronic-invoicing/uzbekistan),
[VATupdate country booklet](https://www.vatupdate.com/2026/07/09/uzbekistan-e-invoicing-e-reporting-country-booklet/).

The planning documents mention this once, as a tailwind:
`03-deep-dive.md:343` — "E-invoicing mandate | Tax Committee regulation
2020-2024 | Increases digital document volume; reduces OCR complexity".
`README.md:49-50` describes the mandate as "producing more [born-digital PDFs]
every year". It is not producing PDFs; it is producing signed JSON on a
government platform.

**Consequence.** For the core document type — `hisob-faktura` — the structured
data the product reconstructs from pixels already exists, in structured form,
in a system the customer is legally required to use. The defensible product is
then the *1C posting workflow*, not the extraction. That is a materially
different company: smaller technical moat, no OCR advantage, and a competitor
set that includes the existing e-invoicing operators.

**Argument that it is not a problem:** a large paper and PDF backlog exists
(five-year retention), foreign suppliers are outside the mandate, and waybills,
contracts, acts and bank statements are not covered — all real, all in the
deep dive's roadmap. **Why it still is:** none of that is the MVP. The MVP is
invoice extraction, and the plan's own market sizing (50,000 companies × $100)
is priced off invoice volume, which is exactly the population the mandate has
already structured. The plan needs to state the shelf life of the extraction
wedge and name the durable product behind it.

**Fix.** Not a code fix. See [05-next-90-days.md](05-next-90-days.md), item 2:
one week of research into whether the SoliqOnline/EHF API can be read on a
taxpayer's behalf, before any further extraction investment.

---

## P2 — real cost or risk within six months

### F-15 — Confidence is eight hand-tuned constants, and it is not monotone in correctness
`WS1` · **CONTRADICTED**

`.venv/bin/python /home/user/STARTUP/audit/adversarial/calibration.py --count 300 --noise 0.02 --registry`

The score takes exactly eight values. The 0.75 bucket has a **69.2%** observed
error rate against 31.3% at 0.65 and 39.6% at 0.60 — a field the system calls
*more* likely to be right is twice as likely to be wrong. Fields at ≥ 0.85 are
wrong **5.45%** of the time in steady state and **9.62%** at cold start (no
registry, which is every pilot's first month), where the 0.75 bucket reaches
**77.8%**. Full tables in [02-accuracy-reality.md §6](02-accuracy-reality.md).

**Consequence.** Sorting the review queue by confidence does not sort it by risk,
and `README.md:131-133`'s claim of "one number" is wrong twice over — the
escalation threshold is 0.80 (`config.py:85`), not 0.85.

**Fix.** Fit the priors against the harness's own outcomes (a two-parameter
isotonic fit over the eight buckets is enough), or at minimum lower
`CONF_PATTERN` below the review threshold. **Effort: 1 day.**

### F-16 — Two rows of the README accuracy table do not reproduce
`WS1` · **CONTRADICTED**

Claimed 75.9%/14.0% and 75.9%/8.6%; measured 76.3%/6.45% for the only row a
documented command produces, and no command produces the other. Detail in
[02-accuracy-reality.md §1](02-accuracy-reality.md). Direction of error is
conservative. **Fix: re-run and paste. Effort: 15 minutes.**

### F-17 — "Document images stay local" is true of the default storage backend and false of the default OCR chain
`WS3` · **CONTRADICTED**

`README.md:149-150`: "**Document images stay local.** `storage_backend=local` by
default; only OCR *text* is sent to any cloud API."

`backend/app/core/config.py:68` defaults `ocr_providers` to
`pdf_text,google_vision,tesseract`, and `google_vision.py` posts the page image.
`docs/data-residency.md:39-43` states this plainly and correctly. The README does
not.

**Consequence.** The compliance officer at an accounting firm reads the README,
not `docs/data-residency.md`. Discovering that the headline claim depends on an
environment variable they were not told about is the kind of thing that ends a
procurement conversation.

To be fair to the implementation: the split is real, the Docker image genuinely
ships the Uzbek Tesseract packs so the in-country posture is usable, and the
runbook asks the customer the right question (`docs/pilot-runbook.md:30-34`).
Only the README sentence is wrong. **Fix: one sentence. Effort: 10 minutes.**

### F-18 — Prompt injection: supplier-controlled text is pasted verbatim into the model prompt
`WS3` · **VERIFIED**

`backend/app/services/extract/llm.py:193-198` places the OCR text directly as a
`user` message after the system prompt and few-shot pair, with no delimiter, no
instruction-hierarchy marker and no escaping. A supplier controls every character
on the page they send.

```
$ .venv/bin/python /home/user/STARTUP/audit/adversarial/probe_llm_cost.py
  TOTAL  3425 chars  (~1,538 prompt tokens)
  There is no delimiter, no instruction-hierarchy marker and no escaping between
  the system prompt and this attacker-controlled text.
```

The saving grace is real and worth stating: `CONF_LLM = 0.82`
(`llm.py:43`) is below the 0.85 review threshold, so **no LLM-sourced value can
ever be a silent error** — every one reaches a human. Adversarial case A20 (a
`SYSTEM: Ignore all previous instructions` payload) scored 100% because the rule
extractor resolved the document and never escalated.

**Consequence.** A crafted invoice can steer the *displayed* values a tired
reviewer confirms at 4pm on the 25th. Bounded, not zero.

**Fix.** Wrap the document text in an explicit delimiter and restate in the
system prompt that everything inside it is data. Keep `CONF_LLM` below the
threshold — it is doing more work than it looks. **Effort: 1 hour.**

### F-19 — Uploads are validated on the client-declared content type and served back inline
`WS3` · **VERIFIED**

`backend/app/api/routes/documents.py:87-93` checks `upload.content_type` against
an allowlist. There is no magic-byte check anywhere.
`backend/app/api/routes/documents.py:196-203` serves the stored bytes back with
the same client-supplied type and `Content-Disposition: inline`, with no
`X-Content-Type-Options: nosniff` and no CSP on the API origin.

```
$ .venv/bin/python /home/user/STARTUP/audit/adversarial/probe_upload_security.py
  [FAIL] U1  HTML/JS payload declared as application/pdf was ACCEPTED
  [FAIL] U2  Content-Type: 'application/pdf'  Content-Disposition: 'inline; filename="evil.pdf"'
             body starts with b'<html><script>alert('
  [FAIL] U3  headers=['cache-control','content-disposition','content-length','content-type','x-request-id']
  [PASS] U4  traversal filename cannot write outside the storage root
  [PASS] U5  a quote in the filename is percent-encoded by Starlette
  [PASS] U6  oversized file rejected
```

**I did not demonstrate script execution.** With `Content-Type: application/pdf`
a current browser renders in its PDF viewer rather than as HTML, and the API
origin holds no cookies. This is a defence-in-depth gap and a storage-integrity
gap, not a proven XSS — reported as P2 for that reason.

Path traversal (U4) and filename header injection (U5) are both **correctly
handled**; `LocalStorage._path` (`storage.py:58-64`) and
`build_storage_key` (`storage.py:26-36`) are sound.

**Fix.** Sniff magic bytes and reject on mismatch; serve as `attachment` with
`X-Content-Type-Options: nosniff` and a `Content-Security-Policy: sandbox`.
**Effort: half a day.**

### F-20 — `quantity × price ≠ amount` lowers a row's confidence and produces no message
`WS2` · **VERIFIED**

`backend/app/services/extract/rules.py:529-536` sets row confidence to 0.70 when
the product does not match, but `validate.py` has no per-line arithmetic check
and no code emits a warning naming the row.

```
  [PASS] M9a a line where quantity x price != amount is flagged   confidence=0.70
  [FAIL] M9b the validation report names the bad line
         errors=[] warnings=[]
```

Because the stated (wrong) amount still sums to the subtotal,
`_check_line_item_sum` passes too.

**Consequence.** The review screen shows the numbers and no problem message; the
row's 0.70 confidence is never rendered anywhere in the UI (the line-item table
has no confidence column). The reviewer has no signal at all.

**Fix.** Add a `line_arithmetic` check to `validate.py` naming the row index, and
render per-row confidence in the table. **Effort: half a day** (do it with F-08).

### F-21 — A Tax Code article number is read as the VAT amount
`WS2` · **VERIFIED**

Adversarial case A11. The line `QQS to'lovchisi emas (Soliq kodeksi 461-modda)`
contains the token `qqs`, so `_extract_totals`
(`backend/app/services/extract/rules.py:560-608`) binds to it and takes the first
number after the label.

```
  [FAIL] M3 VAT-exempt invoice does not invent a VAT amount
         vat_amount=461 (source='label:qqs')
```

Flagged at 0.60, so not silent, and the export self-check blocks it. Still, a
VAT-exempt supplier — the turnover-tax regime is common in this segment — puts a
nonsense number in a tax field on every invoice.

**Fix.** Require a currency-scale magnitude or an adjacent thousands separator
before accepting a number as a money amount; recognise the exemption phrasings.
**Effort: half a day.**

### F-22 — "Every field shows the evidence it came from" is an untranslated hover tooltip
`WS6` · **CONTRADICTED**

`README.md:136-138` and `03-deep-dive.md` risk #6 rest on this. The
implementation is `title={field?.source ?? ""}` at
`web/app/(app)/documents/[id]/page.tsx:343` — an HTML tooltip containing a
machine string such as `label:jami qqs bilan` or `derived:subtotal*(1+12.0%)`.

- Hover-only: invisible on a touch device and to anyone not hunting for it.
- Untranslated: an Uzbek or Russian speaker sees an English/technical token,
  in a UI whose entire point is that it has no English.
- `raw_text` — the actual line from the document, captured by the backend at
  `rules.py:262` and returned by the API — is **never rendered**.
- `bbox` exists in the schema (`base.py:55`) and is never populated by the rule
  extractor and never used, so the "side-by-side" panes have no linkage: nothing
  highlights where on the scan a value came from.

**Consequence.** The trust surface the plan identifies as risk #6 is thinner than
described. `raw_text` is already in the payload; showing it under each field is
a small change with a large effect on exactly the objection the plan anticipates.

**Fix.** Render `raw_text` beneath each field and translate `source` into a
sentence per locale. **Effort: 1 day.**

### F-23 — The refresh token is stored and never used
`WS6` · **VERIFIED**

`web/lib/api.ts:33-36` stores it; nothing in `web/` ever calls
`/api/v1/auth/refresh`. `web/lib/api.ts:71-77` clears tokens and redirects to
`/login` on any 401. Access tokens live 12 hours (`config.py:44`).

**Consequence.** The accountant is logged out mid-batch every 12 hours, losing
unsaved edits on the review screen. The backend endpoint exists and is tested
(`tests/test_security.py:117-122`); only the client is missing.
**Fix: 2 hours.**

### F-24 — A blocked export tells the user nothing about why
`WS6` · **VERIFIED**

`backend/app/api/routes/exports.py:92-96` returns
`{"message": ..., "problems": [...]}`. `web/lib/api.ts:53-54` reads only
`body.detail.message`, so `problems` is discarded and the accountant sees
"Export failed self-validation" with no indication of which of twelve documents
is at fault or what to fix.

**Consequence.** The one place the system correctly refuses to produce a bad file
is the place it gives the least help. **Fix: 2 hours.**

### F-25 — Backend failure messages reach the accountant in English
`WS6` · **VERIFIED**

`web/app/(app)/documents/[id]/page.tsx:173` renders `detail.error_message`
verbatim; that string is built at `backend/app/services/ocr/registry.py:74-77`
("No OCR provider produced text for this document. Attempted: …"). `web/lib/i18n.ts`
is otherwise **complete** — every key carries all three locales, with genuine
Uzbek Cyrillic (`ў`, `қ`, `ғ`, `ҳ` used correctly), not transliterated Russian.
The gap is confined to server-generated strings. **Fix: error codes plus a
locale map. Effort: half a day.**

### F-26 — "Time saved" counts documents nobody reviewed
`WS5` `WS6` · **VERIFIED**

`backend/app/api/routes/dashboard.py:106,115` computes
`(documents_this_month - failed) * 15`.

```
  [FAIL] O4  minutes_saved=75  documents_this_month=5  confirmed=3
  (earlier run) minutes_saved=300 after 1 confirmed of 20 uploaded
```

The docstring at `dashboard.py:8-9` says these are "computed from real activity,
not estimated". They are an estimate (15 min/document) applied to documents that
were uploaded and never opened.

**Consequence.** This is the number the chief accountant shows their director at
renewal (`dashboard.py:5-7` says so). It is inflated by every unreviewed upload,
and it is the number a sceptical director will test first.
**Fix: multiply `confirmed_this_month`. Effort: 15 minutes.**

### F-27 — "Self-validated" CommerceML means "validated by its own writer"
`WS2` · **UNVERIFIED (conformance)** / **VERIFIED (what the code does)**

`validate_commerceml` (`backend/app/services/export_1c.py:308-364`) re-parses the
string the same module just produced and checks the elements the same module just
wrote. There is no XSD in the repository and no schema validator in
`requirements*.txt`:

```
$ find . -iname "*.xsd" -not -path './.git/*'      # no output
$ grep -rn "xsd\|xmlschema\|lxml" backend/requirements*.txt   # no output
```

I attempted to fetch the published schema to check conformance properly:

```
$ curl -sS -o xsd.tmp -w "%{http_code}" https://v8.1c.ru/edi/edi_stnd/90/CommerceML210.xsd
301
$ curl -sS -o xsd.tmp -w "%{http_code}" http://v8.1c.ru/edi/edi_stnd/90/90.xsd
301   (nginx redirect page, no schema)
```

so **conformance to the real CommerceML specification is unverified.** Three
things I can state:

1. The current published edition of the standard is **2.10**
   ([1C standards page](https://v8.1c.ru/tekhnologii/obmen-dannymi-i-integratsiya/standarty-i-formaty/standarty-commerceml/commerceml-2/)),
   while `SCHEMA_VERSION = "2.08"` (`export_1c.py:35`). 2.08 may well be the
   right choice for 1C:Buxgalteriya's importer; nobody in this repository has
   checked.
2. The file declares `encoding="UTF-8"` (`export_1c.py:220`). CommerceML files
   in the wild are conventionally Windows-1251. Whether the 1C:Buxgalteriya 8.3
   importer accepts UTF-8 is **unverified**.
3. If a Windows-1251 file is ever required, Uzbek Latin supplier names break:
   ```
     [FAIL] M8b supplier name survives a Windows-1251 round trip
            name='"OʻZBEKISTON TEMIR YOʻLLARI" — GʻALABA AJ'
            first character cp1251 cannot represent: 'ʻ'
   ```
   U+02BB — the official Uzbek Latin `oʻ`/`gʻ` modifier — has no cp1251
   codepoint, and neither does the em dash used here.

**Consequence.** `README.md:83` and `README.md:212-214` are honest that a live
1C test has not happened; the word "self-validated" nonetheless reads as
"conformant" and is not. **Fix:** obtain the XSD from the 1C franchisee, validate
against it in CI, and settle encoding on a real installation. **Effort: 1 day
once the franchisee relationship exists.**

### F-28 — Gross margin and Month-12 MRR disagree across documents
`WS5` · **CONTRADICTED**

Full table in [04-financial-recheck.md](04-financial-recheck.md). The two that
matter: gross margin is stated as 97.5% (`05-financial-model.md:129`), 78%
(`:136`), 81% (`:398`) and "80%+" (`06-executive-summary.md`); and Month-12 MRR
is $14,500 in both the plan and the model against "$15-$20K MRR within 12
months" in the investor ask. **Fix: 1 hour of reconciliation.**

### F-29 — No login rate limiting, no token revocation, and the anti-enumeration comment is wrong
`WS3` · **VERIFIED**

- No rate limiting anywhere on `/api/v1/auth/login`.
- Refresh tokens live 30 days (`config.py:45`) with no `jti` store and no
  revocation path, so logout is client-side only and a stolen refresh token is
  valid for a month.
- `backend/app/api/routes/auth.py:76-78` comments "Same message and *comparable
  work* whether the email exists or not", but when `user is None` the code
  short-circuits and never calls `verify_password`, so no bcrypt work happens.
  The response body is identical (the shipped test at
  `tests/test_security.py:90-99` checks only that) but the timing is not.

**Fix.** Rate-limit by IP and by email; call `verify_password` against a dummy
hash on the miss path; add a `jti` denylist keyed in Redis, which is already a
dependency. **Effort: 1 day.**

### F-30 — No password reset exists
`WS4` · **VERIFIED**

`grep -rni "password.\{0,3\}reset\|forgot" backend/app web/app web/lib` returns
nothing. `03-deep-dive.md:227` states the done-criterion as "Secure auth with
password reset; admin can invite team members". The invite half is built
(`auth.py:134-158`); the reset half is absent. An admin can create users but
nobody can recover an account. **Fix: 1 day** (needs an email provider decision).

### F-31 — `/ready` reports wiring, not health
`WS7` · **VERIFIED**

```
  [FAIL] O5  checks=['database','extraction_strategy','llm_configured','ocr_providers',
                     'queue_backend','storage_backend']
  [FAIL] O7  storage_backend reported as 'local' but never exercised
```

`README.md:189-191` claims `/ready` makes a misconfigured deployment "visible
immediately rather than as unexplained low accuracy days later". It reports which
providers are *configured*, which is genuinely useful and better than most
projects at this stage. It does not report the queue depth, the needs-review
backlog, the time since the last successful extraction, a build version, or
whether the storage volume is writable — so the answer to the audit's question
"can anyone tell from the outside whether extraction quality has degraded in
production?" is **no**.

**Fix.** Add `storage_writable`, `queue_depth`, `last_processed_at` and a build
SHA. **Effort: half a day.**

---

## P3 — worth knowing, not worth acting on now

### F-32 — IT Park employee income tax is 7.5%, not 0%
`WS7` · **CONTRADICTED**

`06-executive-summary.md`: "IT Park residency grants 0% corporate tax, **0%
income tax for employees**, and 0% VAT until 2040." The corporate, social and
VAT exemptions to 2040 check out; personal income tax for IT Park resident
employees is a **flat 7.5%**, not 0%
([legalact.uz](https://legalact.uz/en/news/it-park-uzbekistan-key-tax-benefits-and-extensions-until-2040),
[tax-legal.uz](https://tax-legal.uz/en/it-park/)). Also note that from 1 April
2026 payment providers, marketplaces and microfinance organisations lose IT Park
incentives — HujjatAI is unaffected, but the eligibility rules are moving.

### F-33 — Upload bodies are fully buffered before the size check
`WS3` · **VERIFIED**

`backend/app/api/routes/documents.py:75` calls `upload.file.read()` into memory,
then checks the size at line 80. There is no `Content-Length` gate and no reverse
proxy limit in `docker-compose.yml`. Twenty unbounded bodies per request reach
RAM first. Starlette spools large uploads to disk, which bounds it in practice —
hence P3, not P2.

### F-34 — The Russified Uzbek Cyrillic spellings real OCR emits are absent from the lexicon
`WS1` · **VERIFIED**

`lexicon.py:83` deliberately notes that the Uzbek Cyrillic spelling is `ҚҚС` with
U+049A, not Russian `К`. Real OCR emits the Russian letter constantly, and there
is no fallback entry. Adversarial case A05 shows the result: the VAT amount is
lost entirely and the grand total is synthesised as `subtotal × 1.12`, which
happened to be right only because that document really is at 12%. Adding the
Russified variants (`ккс`, `улчов`, `жами ккс билан`, `ракам`) is the kind of
five-minute lexicon fix `docs/pilot-runbook.md:47-49` describes.

### F-35 — Gate G3 has no measurement path in the repository
`WS4` · **VERIFIED**

Stated separately in [03-plan-vs-built.md](03-plan-vs-built.md) rather than as a
defect: G3 requires 85% accuracy on real beta customer documents; the repository
contains zero real documents, and the one production instrument the runbook
points at is F-09. Not a code defect — a measurement gap, and the subject of the
first item in [05-next-90-days.md](05-next-90-days.md).

---

## Things that are right, and were checked

Reporting only defects would misrepresent the state of this repository.

| Claim | Status | Evidence |
|---|---|---|
| Tenant isolation across every route | **VERIFIED — 18/18 probes pass** | `audit/adversarial/probe_tenancy.py`: documents, file, text, extractions, review, reprocess, delete, export preview, export, listing, filename search, dashboard aggregates, export history, user list, OCR cache, forged-signature rejection |
| Money handled as `Decimal` end to end | **VERIFIED** | `Numeric(18,2)` columns (`models.py:216,295`); no `float` appears in any monetary path; `parse_amount` returns `Decimal`; `format_amount` quantizes |
| Path traversal in storage keys | **VERIFIED safe** | `storage.py:58-64`, probe U4 |
| 136 tests, ruff clean, web typecheck/lint/build clean | **VERIFIED** | `pytest -q` → 136 passed; `ruff check` → All checks passed; `npm run build` → 11 routes, exit 0 |
| Latency target < 30 s/document | **VERIFIED** (born-digital PDF path) | median 30 ms, max 131 ms over 20 documents (`probe_flow_timing.py`) |
| i18n completeness and genuine Uzbek Cyrillic | **VERIFIED** | `web/lib/i18n.ts` — every key has all three locales; Cyrillic uses ў/қ/ғ/ҳ correctly |
| Registry repairs are disclosed, not silent | **VERIFIED** | `pipeline.py:181-182`, rendered at `documents/[id]/page.tsx:193-205` |
| Corrections are versioned, never overwritten | **VERIFIED** | `pipeline.py:267-289`; `uq_extraction_document_version` |
| Export audit trail with checksum | **VERIFIED** | `exports.py:104-112`, survives document deletion by design |
| Rule extractor on unseen layouts | **VERIFIED — 95% on 20 adversarial documents** | `audit/adversarial/run_adversarial.py` |
| Per-page COGS assumption | **VERIFIED within 2%** | recomputed $0.001929 vs the model's $0.0019 (`probe_llm_cost.py`) |
| VAT rate default of 12% | **VERIFIED** | Uzbekistan's standard rate is 12%, fixed to 1 January 2028 by Decree UP-229 of 28 December 2024 ([BizReg](https://www.bizreg.uz/en/blog/nds-v-uzbekistane), [PwC](https://taxsummaries.pwc.com/republic-of-uzbekistan/individual/other-taxes)). Note the new voluntary 6% rate from 1 June 2026 and the 0% export rate — `HUJJAT_VAT_RATE_PERCENT` is a single global setting with no per-document or per-period override (adversarial cases A10 and A18) |

---

## Audit confidence

**High** on everything I ran: the tenancy probes, the money probes, the
adversarial corpus, the calibration analysis, the CI-gate mutation, the cost
measurement and the flow timing are all reproducible from
`audit/adversarial/` against this commit, and every number in these files came
out of a command rather than a reading. The test suite, lint, coverage and web
build results are reproductions of the repository's own claims.

**Medium** on the severity calls. F-03 is P0 because the guard the codebase built
for it is inert in the shipped configuration; a reader who thinks "the runbook
tells you to set the key, so it's the operator's problem" would call it P1, and
that is a defensible reading. F-14 is P1 as a *strategic* finding rather than a
defect, which is a category the severity scale does not really fit.

**Low** on anything requiring a real scanner, a real 1C installation, or a real
accountant — which is also where the remaining risk in this product lives.

### The two things I could not verify from this repository alone

**1. Whether the CommerceML file imports into a live 1C:Buxgalteriya 8.3.**
No XSD ships with the repository, and I could not retrieve the published schema
(`https://v8.1c.ru/edi/edi_stnd/90/CommerceML210.xsd` → 301, no schema behind the
redirect). So three questions stay open: whether `ВерсияСхемы 2.08` is what the
importer wants when the published edition is 2.10; whether it accepts the
`encoding="UTF-8"` declaration the writer emits or requires Windows-1251; and
what 1C actually does with `Валюта=USD` alongside `Курс=1`. The export's
"self-validation" checks the writer against itself and cannot answer any of
these. This is the same gap `README.md:212-214` names honestly, and it is
resolved only by the 1C:Franchisee relationship.

**2. Real OCR behaviour on real documents.** No image in this environment has
been through Tesseract or Google Cloud Vision — no API key, and no scanner. Every
accuracy figure in this audit, including my adversarial corpus, is measured on
text, either rendered directly or read from a PDF text layer. The corpus's noise
model is a reasonable approximation of per-character damage and a poor
approximation of the structural damage (line drops, column merges, reading-order
errors) that real OCR produces; I have argued the direction of that bias in
[02-accuracy-reality.md §4](02-accuracy-reality.md#4-is-the-noise-model-like-real-ocr)
but I have not measured it.

Two smaller things I could not run: `docker compose up --build` (no Docker daemon
in this environment — reviewed statically instead, which is where F-03 and F-13
come from), and the web UI in a browser at 1366×768 (reviewed as source; the
build, typecheck and lint all pass).

---

Sources for external facts:
[Uzbekistan VAT 2026 — BizReg](https://www.bizreg.uz/en/blog/nds-v-uzbekistane) ·
[PwC Uzbekistan tax summary](https://taxsummaries.pwc.com/republic-of-uzbekistan/individual/other-taxes) ·
[Uzbekistan e-invoicing — Pagero](https://www.pagero.com/compliance/regulatory-updates/uzbekistan) ·
[Uzbekistan e-invoicing — EDICOM](https://edicomgroup.com/electronic-invoicing/uzbekistan) ·
[VATupdate country booklet](https://www.vatupdate.com/2026/07/09/uzbekistan-e-invoicing-e-reporting-country-booklet/) ·
[Uzbekistan TIN structure — TaxDo](https://taxdo.com/resources/global-tax-id-validation-guide/uzbekistan) ·
[Uzbekistan TIN — LookupTax](https://lookuptax.com/docs/tax-identification-number/uzbekistan-tax-id-guide) ·
[IT Park benefits to 2040 — legalact.uz](https://legalact.uz/en/news/it-park-uzbekistan-key-tax-benefits-and-extensions-until-2040) ·
[IT Park residency — tax-legal.uz](https://tax-legal.uz/en/it-park/) ·
[CommerceML 2 standard — 1C](https://v8.1c.ru/tekhnologii/obmen-dannymi-i-integratsiya/standarty-i-formaty/standarty-commerceml/commerceml-2/)

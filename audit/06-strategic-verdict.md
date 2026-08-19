# Workstream 8 — The strategic verdict

Five direct answers.

---

## 1. What did this execution actually prove?

**That a deterministic, offline, mixed-script extractor for Uzbek invoices is
buildable and behaves.** Not "an AI product is possible" — something narrower
and more useful: that label-based extraction over Uzbek Latin / Uzbek Cyrillic /
Russian text, with cross-field arithmetic validation and a counterparty registry,
handles a wide range of real invoice *shapes* without a model call. My 20
adversarial documents — a second table on the page, a two-page invoice with a
repeated header, merged table columns, digits inside a supplier name, per-line
VAT rounding, label synonyms the corpus never prints, the buyer block printed
first — scored **95%**, and every one of them is a layout the generator that
produced the training-and-test corpus cannot express. That is a genuine
generalisation result, and it is more than the README claims for itself.

**That tenant isolation holds.** 18 of 18 probes across every route, including
the ones the shipped test suite does not cover (`/extractions`, `/reprocess`,
`/exports/preview`, the dashboard aggregates, the OCR cache). For a product whose
buyers hold other companies' financial records, this is the claim that had to be
true and is.

**That the money paths use `Decimal` end to end**, that path traversal is
correctly defended, that the export carries a checksummed audit trail, and that
corrections are versioned rather than overwritten — the plumbing an accounting
product needs and that most prototypes skip.

**That the architecture decision was right.** The plan specified LLM-first with
rules as a later optimisation. The build inverted it. That inversion gives
reproducibility (a chief accountant who gets two answers for one invoice stops
paying), near-zero marginal cost, and full offline operation — which turns out to
be a compliance feature, not just a cost feature. It is the strongest judgement
call in the repository.

---

## 2. What does it only *appear* to have proven?

**"100% accuracy."** The corpus generator prints 51 label strings; 50 of them are
already in the extractor's lexicon. It is a lookup table tested against itself.
You can delete 104 of 138 lexicon entries and CI still reports 100%. The README
says the number is a regression baseline, which is correct and honest; a reader
skimming the table will still take it as an accuracy claim.

**"82.1% with 3.7% silent errors."** Produced with the answer key in the loop:
the evaluation seeds the counterparty registry from the corpus's own ground-truth
name table, so two of ten scored fields become a TIN-indexed lookup. Without it
the same corpus scores 76.3% with a **6.45%** silent error rate — and cold start
is what every pilot's first month looks like.

**"Confidence means check this."** The score takes eight hand-written values and
is **not monotone in correctness**: fields at 0.75 are wrong 69% of the time,
fields at 0.65 are wrong 31% of the time. Above the 0.85 threshold the observed
error rate is 5.45% — one wrong value in eighteen the accountant is told not to
check. Every claim about review workload rests on that line, and the line is
arbitrary.

**"Corrections are the product's data moat."** Half the mechanism is dead code.
`template_hints_for` is never called; `ExtractionContext.template_hints` is never
populated or read. The dashboard tells the customer `template_active: true` about
a capability that does nothing. The counterparty registry half *does* work — but
that is a lookup table, not a model, and it is not a moat.

**"The entire Phase 2 MVP is built and verified."** 6 of 8 features built, 2
partial; of the 8 done-criteria, 3 met, 3 unmeasurable without customers, 2 not
met. Line items cannot be edited. There is no password reset.

**"Conducted 30+ interviews… three companies committed to paid pilots."** The
execution plan lists these as gates G1 and G2, not started. The README says
they cannot be done by software. A careful investor deflates this on the first
diligence call, and it costs more than everything else on this list combined.

---

## 3. The single highest-information experiment to run next

**Put 300 real invoices, from at least 15 distinct suppliers across 3
prospective customers, through the system, and measure four numbers: field
accuracy, silent error rate, line-item row accuracy, and median accountant
seconds per document with a stopwatch.**

Specification, cost and labelling protocol are in
[03-plan-vs-built.md §4](03-plan-vs-built.md). Roughly **$300 and two weeks**,
most of it the founder collecting documents.

Why this and not more building:

- **Everything downstream is conditioned on it.** Gate G3 is unmeasured. The
  accuracy figures are measured against the extractor's own vocabulary. Nobody
  knows which of the 138 untested lexicon entries matter or which 138 *missing*
  ones matter more.
- **It measures the number the financial model is missing.** Break-even review
  time is **7.5 minutes per document** (see
  [04-financial-recheck.md §2](04-financial-recheck.md)). Above that the product
  does not beat manual entry at any volume or price. Nobody has measured it. It
  costs a stopwatch.
- **It is the cheapest way to find the failures that matter.** Every defect this
  audit found in extraction — credit-note sign loss, currency misreads, Tax Code
  article numbers read as VAT — came from writing documents the generator cannot
  produce. Real customers produce those documents for free, in volume, and in
  shapes no auditor would think of.
- **More building has negative expected value right now.** Three P0 defects sit
  in code paths that only real documents exercise. Adding features on top widens
  the surface that has never met a real invoice.

The three P0 fixes (F-01, F-02, F-03) are not an alternative to this experiment;
they are a prerequisite for running it in front of a customer.

---

## 4. Is the moat argument sound?

**No, as stated. There is a real defensibility argument here, but it is not the
one the plan makes.**

The plan says accumulated corrections are the moat and quantifies it at "30,000+
real-world labeled documents after 6 months; no competitor can replicate this
without equal market penetration" (`03-deep-dive.md:285`).

**How many corrections before a model measurably beats the rules?** Estimating
from what this repository shows:

- The extractor scores ~76-82% on noisy synthetic input and 95% on unseen
  layouts. A learned model has to beat that, on the same 10 fields, before it is
  worth switching to.
- The published literature floor for fine-tuning a document-understanding model
  (LayoutLM-family) to production accuracy on a new document type in a
  low-resource language is on the order of **2,000-5,000 labelled documents per
  layout family**, and Uzbek invoices span at least three (classic, compact,
  two-column) across three scripts.
- Corrections are not full labels. `pipeline.py:259-265` records one `Correction`
  row per *changed field*, and only for fields the human touched. A confirmed
  document with two edits yields two labels and eight unlabelled fields, not ten.
  My measurement says ~2.8 of 10 fields per document need attention, so a
  confirmed document yields **roughly 1-3 usable labels**, not 10.

So: **on the order of 10,000-20,000 confirmed documents to assemble a training
set that could plausibly beat the rules on the header fields**. At the plan's own
Month-12 volume — 100 customers averaging perhaps 300 documents/month — that is
reached in **month 1 or 2 of a 100-customer base**, i.e. around Month 13-14.
Reachable. The plan's "30,000 in 6 months" is optimistic on timing but the right
order of magnitude.

**Why it is still not a moat.** Three reasons:

1. **A better-funded competitor does not need your corrections.** The rules in
   `lexicon.py` are 190 label strings. A competent team reproduces them in two
   weeks from 50 sample invoices, and current frontier models extract these
   fields zero-shot at accuracy that is likely already competitive with the rules
   on clean input. The data advantage has to beat *that* baseline, not a blank
   page.
2. **The data is per-tenant by design and by promise.** `templates.py:16-19`
   commits that "vendor knowledge is never shared across tenants: one customer's
   supplier list is competitively sensitive information." That is the right
   promise and the right posture for this market — and it means the corpus that
   accumulates is 100 separate small corpora, not one large one, unless every
   customer signs a data-use term that contradicts the sales pitch.
3. **The mandate is eroding the input.** If e-invoices arrive as structured JSON
   (F-14), the labelling problem the corrections solve disappears for the
   document type that generates most of them.

**The defensibility that is actually real** is the boring kind and the plan
already names it in a different section: the **1C:Franchisee channel**. ~200
partners, each with an installed base, each motivated by a $50 referral fee, each
requiring a relationship. That is slow to build, slow to copy, and it survives
every technology shift discussed above. The moat section should be rewritten
around the channel, and the correction corpus described as a cost curve rather
than a barrier.

---

## 5. The strongest case for killing this project

*Argued as hard as I can, then judged.*

Uzbekistan mandated real-time-clearance e-invoicing in **January 2020**. Every
B2B invoice between registered taxpayers is already issued as signed JSON through
a state platform. HujjatAI's core technical achievement — reconstructing
structured invoice data from pixels — solves a problem the government solved six
years ago, for the exact document type the entire market sizing is priced on. The
plan mentions the mandate once, in a table, as a *tailwind*. That is not a
misjudged risk; it is an unexamined one, in the one place where being wrong
invalidates the wedge.

Underneath that: the technical asset is 190 label strings and a validation
function, reproducible in a fortnight. The "moat" is half dead code — the layout
learning is never called. The accuracy evidence is a corpus measured against its
own vocabulary with the answer key seeded into the evaluation. The confidence
score that gates every tax-critical value is eight hand-written constants and is
not monotone in correctness. Three arithmetic defects reach the export silently,
including one that turns a credit note into a sale. The investor summary claims
customer validation that the execution plan lists as not started. And the entire
value proposition rests on a review-time number — break-even 7.5 minutes — that
nobody has ever measured with a real accountant.

Meanwhile the same founder-months could be spent on an integration business:
pull structured e-invoices from the state platform, post them into 1C, charge for
the plumbing. Same customer, same channel, same price point, no OCR, no accuracy
risk, no tax-penalty liability, and a product that gets *more* valuable as the
mandate deepens rather than less.

**Does it hold? Partly — and the part that holds is an argument for a pivot, not
a shutdown.**

What survives: the e-invoicing point is real, serious, and unaddressed, and it
should reshape the roadmap this quarter. The moat argument is wrong as written.
The traction claim must be corrected before any investor sees it.

What does not survive: the conclusion. Three things the kill-case ignores.

- **The extraction problem does not disappear; it shrinks and moves.** Five-year
  retention means a large paper and PDF backlog exists today. Waybills, acts,
  contracts and bank statements — the deep dive's own roadmap — are not covered
  by the invoice mandate. Foreign suppliers are outside it entirely. That is a
  smaller market than $60M, and it is not zero.
- **The hard part was never the OCR.** It is getting clean data *into
  1C:Buxgalteriya* without a consultant visit per installation, and the
  CommerceML writer with stable UUID5 identifiers and OKEI unit codes is real
  work that transfers **unchanged** to the e-invoice pipeline. The pivot the kill
  case proposes reuses roughly half this codebase — the export, the tenancy, the
  review UI, the validation — and discards the OCR chain.
- **The channel is the asset, and it is unbuilt either way.** Whether the input
  is a scan or a JSON payload, the company that owns relationships with 200 1C
  franchisees wins. Killing the project does not advance that; running the
  300-document experiment and the SoliqOnline API investigation in parallel does,
  because both require the same conversations with the same partners.

**Verdict: do not kill. Fix the three P0 defects, correct the executive summary
this week, and spend the next two weeks on two experiments in parallel — 300 real
invoices through the pipeline, and one week establishing whether the
SoliqOnline/EHF API can be read on a taxpayer's behalf.** The second experiment
decides whether this is a document-AI company or an accounting-integration
company. That is a question worth two weeks and it has never been asked.

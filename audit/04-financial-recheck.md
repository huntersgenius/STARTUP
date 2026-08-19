# Workstream 5 — Do the financials survive the code?

Recomputed from what the implementation actually does. Assumptions I introduce
are labelled as mine; everything else is sourced to a line in the planning
documents or to a measurement.

---

## 1. Per-document cost, derived from the implementation

`05-financial-model.md:118-123` assumes:

| Component | Model |
|---|---|
| Google Cloud Vision OCR | $0.0015 / page |
| GPT-4o-mini extraction | $0.000075 / page |
| Compute + storage | $0.0003 / page |
| **Total COGS** | **$0.0019 / page** |

### What the OCR chain actually does

`config.py:68` orders providers `pdf_text,google_vision,tesseract` and
`ocr/registry.py:44-70` returns the first that yields text. `pdf_text` costs
nothing and handles born-digital PDFs; `MIN_CHARS_PER_PAGE = 40`
(`ocr/pdf_text.py:26`) decides when to fall through to the paid provider.

The financial model bills **every** page to Vision. The code bills Vision only
for pages with no usable text layer. Uzbekistan's e-invoicing mandate (F-14)
means a large and growing share of incoming documents are born-digital — so the
Vision line, which is **78% of the modelled COGS**, is overstated by whatever
that share is. This is the code making the economics *better* than modelled.

### What the LLM escalation actually costs

Measured by building the real request payload
(`audit/adversarial/probe_llm_cost.py`):

```
  system[0]        1514 chars
  user[1]           354 chars     (few-shot input)
  assistant[2]      494 chars     (few-shot output)
  user[3]          1063 chars     (the document)
  TOTAL            3425 chars  (~1,538 prompt tokens at 2.5 chars/token)

  cost per escalated doc    $  0.000471      (6.3x the model's per-page assumption)
  measured escalation rate       27.3%       (2% OCR noise; 0.0% on clean text)
  blended LLM cost/page     $  0.000129      (1.7x the model's $0.000075)
```

Two things drive the gap. The prompt carries a 1,514-character system message
plus a full few-shot pair on **every** call — 2,362 characters of fixed overhead
against ~1,063 characters of document. And Cyrillic tokenises at roughly 2.5
characters per token against English's ~4, so an Uzbek invoice costs about 1.6×
what the same page would cost in English. Neither is accounted for in the model.

The escalation rate is the input the model never estimated. `overall_confidence`
falls below `llm_escalation_threshold = 0.80` for **0% of clean documents,
27.3% at 2% OCR noise in steady state, and 36.3% at 2% noise cold** — before the
customer has confirmed any supplier (`calibration.py`, with and without
`--registry`). So the LLM line scales with scan quality *and* with account age,
and on the born-digital population it is exactly zero. Using the worse figure
(36.3%) raises the blended LLM cost to $0.000171/page, still 9% of a COGS total
that is negligible.

### Recomputed COGS

```
  recomputed COGS per page  $ 0.001929  vs model's $0.0019  (1.02x)
  at 2,000 pages/month      $      3.86/customer vs the model's $3.80
```

**The model's per-page number survives, within 2%.** The LLM line is understated
by 1.7× and it does not matter, because it is 6.7% of a total that is already
negligible. If anything the true figure is *lower*, because the model bills Vision
for pages the code reads for free.

### The P&L disagrees with the model's own per-page table by 8×

`05-financial-model.md` Month 12: COGS $2,800 on 100 customers. At the stated
tier mix (45% Starter / 40% Professional / 15% Enterprise) and full page caps
that is 177,500 pages, which at $0.0019 is **$337**. The P&L line implies
$0.0158/page — **8.3× the model's own per-page table** — and "Cloud/Infra" is a
separate line ($1,500) so it is not double-counting infrastructure.

Direction: conservative. Both numbers cannot be labelled COGS in the same
document.

---

## 2. Review labour — the number the value proposition actually rests on

`README.md:118-119` states that validation and the registry flag ~13% of
*correct* fields for a second look. I measure **13.1%** (262 of 2,000 fields at
2% noise with the registry on) — that reproduces.

Per document, at 2% noise, out of 10 scored fields:

| | Fields per document |
|---|---|
| Correct and confident (no attention needed) | 6.9 |
| Correct but flagged — false alarms | 1.31 |
| Wrong and flagged — real work | 1.44 |
| **Wrong and confident — silent** | **0.37** |

So roughly **2.8 of 10 fields per document demand the reviewer's attention**,
plus the line-item table, of which only 52.2% of rows are correct (F-08) and none
are editable.

### Break-even review time

Inputs, with sources:

- Manual baseline **15 minutes/document** — `06-executive-summary.md`, and the
  conservative end the code itself uses (`dashboard.py:33`).
- Bookkeeper cost **$300-500/month** — `03-deep-dive.md:191`. **My assumption:**
  $400/month, 168 working hours → $2.38/hour → **$0.0397/minute**.
- **My assumption:** the chief accountant who does the reviewing costs 2× a
  bookkeeper → $800/month → **$0.0794/minute**. This is the number that matters,
  because the product's whole design puts review in front of the chief
  accountant, not the clerk.

Manual cost per document: 15 × $0.0397 = **$0.595**.

Marginal break-even, ignoring the subscription — the point at which reviewing
costs as much as re-typing:

> **R = $0.595 / $0.0794 = 7.5 minutes.**
>
> **Above roughly 7.5 minutes of chief-accountant review per document, the
> product stops beating manual entry at any volume and any price.**

Including the subscription, the volume needed for the Starter tier ($50/month) to
pay for itself:

| Review time R | Documents/month needed to break even (Starter $50) | (Professional $150) |
|---|---|---|
| 1 min | 97 | 291 |
| 2 min | 115 | 344 |
| 3 min | 140 | 420 |
| 5 min | 253 | 758 |
| 7 min | 1,276 | 3,827 |
| 7.5 min | never | never |

**R is the single most important unmeasured number in this business and nobody
has measured it.** Machine time is 30 ms (`probe_flow_timing.py`); human time is
unknown. What is known: the reviewer must check 2.8 flagged fields against the
paper, cannot edit line items in the product at all, and 48% of line-item rows
are wrong under noise — so any row correction happens in 1C afterwards, which is
the manual data entry the product is sold to replace, and it falls *outside* R
where nobody will measure it.

At 3 minutes the product is comfortably worth it for any customer above ~140
documents/month. At 6 minutes it only works for high-volume customers on the
Professional tier. The gap between those two worlds is one UX decision (F-08) and
the calibration of the flagging rate (F-15).

---

## 3. LTV/CAC stressed

`05-financial-model.md:135-141`: ARPC $125, gross margin 78%, lifetime 27 months,
CAC $65 → LTV $2,625, **LTV/CAC 40:1**.

The arithmetic checks (125 × 0.78 × 27 = $2,632, they report $2,625; 3.5% monthly
churn implies 28.6 months, they use 27 — both conservative roundings).

What each variable would have to become for the ratio to fall to an unattractive
**3:1**, holding the others fixed:

| Variable | Model | Break-even at 3:1 | Change required |
|---|---|---|---|
| Monthly churn | 3.5% | **50%** | 14× worse |
| CAC | $65 | **$875** | 13.5× worse |
| ARPC | $125/month | **$9.26/month** | 93% price cut |
| Gross margin | 78% | **5.8%** | COGS 16× the whole model |

**None of these is reachable.** The LTV/CAC figure is not a risk metric for this
business; it is arithmetically unbreakable inside any plausible parameter range,
and quoting 40:1 to an investor signals nothing except that the denominator is
small. An investor who knows the market will discount it on sight.

**The binding constraint is absolute customer count, and the model says so
itself** (`05-financial-model.md:369`). Recomputed:

- Month 12 base case: 100 customers, $14,500 MRR, OpEx $17,600, **net −$5,900**.
- Break-even needs revenue ≥ OpEx / gross margin = $17,600 / 0.81 = **$21,728
  MRR ≈ 150 customers** at the plan's $145 blended ARPC.
- Reaching 150 by Month 12 from ~5 paying customers at Month 4 requires roughly
  **18 gross adds/month sustained for 8 months** against the plan's 5-8.

So the honest statement is: **at the planned acquisition rate the company is
still burning $5,900/month at Month 12 and the seed round is not optional** —
which `05-financial-model.md:186-190` states plainly and to its credit.

---

## 4. Currency: costs are USD, revenue is UZS

- **USD-denominated:** Google Vision, OpenAI, AWS ($450-550/month infrastructure,
  `03-deep-dive.md:93-101`), tools/SaaS.
- **UZS-denominated:** all revenue, all salaries (the largest cost line —
  $13,700/month by Month 12 against $1,500 cloud).

`05-financial-model.md:318` mitigates by pricing in USD-equivalent with customers
paying UZS at the daily rate.

A **15% devaluation**, worked through:

| | Prices pegged to USD (the plan's mitigation) | Prices fixed in UZS |
|---|---|---|
| Revenue in USD | unchanged | −15% |
| COGS in USD | unchanged (1.3% of revenue) | unchanged |
| Gross margin | 78% → 78% | 78% → **74%** |
| Salaries in USD | −15% (cheaper) | −15% (cheaper) |
| Net burn | **improves** | roughly neutral |
| Customer-facing price in soʻm | **+15% overnight** | unchanged |

**The FX exposure is a demand risk, not a margin risk.** With COGS at 1.3% of
revenue and salaries in local currency, a devaluation makes the company *more*
profitable in USD terms and simultaneously raises the sticker price for every
customer by the devaluation amount, on a product they are still deciding whether
to trust. The plan's own worst case (`:319`) identifies exactly this and is
right. The number to watch is churn in the two months after a devaluation, not
gross margin.

---

## 5. Cross-document inconsistencies

Every number that disagrees, with both sources.

| # | Item | Source A | Source B | Note |
|---|---|---|---|---|
| 1 | **Traction** | `06-executive-summary.md`: "Conducted 30+ interviews… Three companies committed to paid pilots" | `04-execution-plan.md:70,879-880`: 15 interviews and 3 LOIs are gates G1/G2, not yet started; `README.md:209` lists them as not done | **F-12 — the most serious of these** |
| 2 | Interview count | `06`: 30+ | `04:70`: target 15 | Summary doubles the plan's own target |
| 3 | Gross margin | `05:129`: 97.5% (per-page) | `05:136`: 78% (unit economics); `05:398`: 81% (Month 12); `06`: "80%+" | Four figures, two documents |
| 4 | Month-12 MRR | `04:735` and `05:213,392`: $14,500 | `06`: "$15-$20K MRR within 12 months" | The ask promises above the plan's own base case |
| 5 | Pricing | `05:92-96`: $50 / $150 / $300 tiers | `06`: "$100-$150/month per company" | The Starter tier, 45% of the modelled mix, is absent from the investor summary |
| 6 | Average price | `05:136`: ARPC $125 | `06`: "50,000 target companies at $100/month" (TAM); `04:735`: $145 at Month 12 | Three averages |
| 7 | COGS | `05:123`: $0.0019/page → $337/month at Month 12 | `05` P&L: $2,800/month | 8.3× apart, both labelled COGS |
| 8 | Accuracy target | `03:114`: "90%+ field extraction accuracy" for MVP | `04:881`: gate G3 is 85% | The done-criterion is stricter than the launch gate |
| 9 | Manual baseline | `06`: "$500-$1,500/month on manual data entry clerks" | `03:191`: bookkeeper salary "$300-500/month" | Consistent only if the customer employs 1-3 clerks; 2,000 pages/month at 15 min is 500 person-hours ≈ 3 FTE |
| 10 | Employee tax | `06`: "0% income tax for employees" | Actual: flat **7.5%** PIT for IT Park residents ([legalact.uz](https://legalact.uz/en/news/it-park-uzbekistan-key-tax-benefits-and-extensions-until-2040)) | F-32 |
| 11 | Churn → lifetime | `05:141`: 3.5% monthly | implies 28.6 months; model uses 27 | Conservative, not an error |
| 12 | Seed round | `06`: "$150-300K seed" | `05:275`: "$1-2M pre-money, 15-20% dilution"; `05` cash chart: "~$200K" | Roughly consistent; the dilution band implies $0.75-2M pre-money |

Items 1, 3, 4 and 7 are the ones a diligence process finds. Item 1 is the one
that costs the round.

---

## 6. What the code changed about the financial story

Three things, and only one of them is bad.

**Better than modelled.** The rules-first architecture and the free `pdf_text`
provider mean COGS on born-digital documents is essentially zero, against a model
that bills Vision on every page. As Uzbekistan's e-invoicing mandate pushes more
documents into born-digital form, the marginal cost of this product goes to zero
faster than the model assumes.

**Neutral.** The LLM line is understated 1.7× and it is immaterial at any volume
in the plan. GPT-4o-mini pricing could triple (the model's own stress at `:338`)
and change nothing.

**Worse than modelled, and unquantified.** The model contains no line for review
labour. It assumes the customer's saving is the full 15 minutes per document. The
true saving is 15 minutes minus R, and R is unmeasured, and the break-even is
7.5 minutes. **Everything in the revenue model above the customer-count line
depends on a number nobody in this repository has ever measured with a real
accountant and a stopwatch.**

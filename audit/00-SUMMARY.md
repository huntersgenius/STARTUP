# HujjatAI — post-execution audit

**3 P0 · 11 P1 · 17 P2 · 4 P3.** Everything below was run, not read.
Detail: [findings](01-findings.md) · [accuracy](02-accuracy-reality.md) ·
[plan vs built](03-plan-vs-built.md) · [financials](04-financial-recheck.md) ·
[verdict](06-strategic-verdict.md) · [90-day plan](05-next-90-days.md).

## Verdict

You built a real product. The backend works, the tests pass, the web app builds,
tenant isolation holds under every probe I could write (18/18), money is handled
as `Decimal` throughout, and the extractor generalises **better than your own
README claims** — 95% on twenty adversarial invoices whose layouts your corpus
generator cannot produce. The decision to put rules first and the LLM second was
the right call and it is the strongest judgement in the repository.

What you have not built is evidence. The headline accuracy numbers measure the
extractor against a vocabulary copied from the extractor, and the 3.7%
silent-error figure is produced with the answer key seeded into the evaluation.
Neither is dishonest — your README warns about the first — but neither tells you
anything about a real customer, and gate G3 remains unmeasured with no working
instrument to measure it.

## The three things that matter

**1. Three defects put a wrong number into the 1C file with no flag.** A credit
note loses its minus sign on all three totals at once, so it balances perfectly
and exports as a *sale* of the same value at 0.95 confidence — an inverted tax
position, in the direction that costs your customer money with the inspectorate.
A USD invoice is labelled UZS at 0.90 confidence and exported at an exchange rate
hard-coded to 1. And the `docker-compose.yml` you ship publishes a JWT signing
key that lets anyone who has read this repository mint a session and read another
company's entire supplier list — the guard you built for exactly this is inert,
because the same file sets `HUJJAT_ENVIRONMENT=dev`. All three are fixed in under
two days. There are three failing tests in `backend/tests/` proving them; they
stay failing until the defects are gone.

**2. Your confidence score is not a probability, and one number in your investor
summary is not true.** Confidence takes eight hand-written values and is not even
*monotone* — fields scored 0.75 are wrong 69% of the time, worse than fields
scored 0.60. Above the 0.85 line one field in eighteen is wrong. Separately:
`06-executive-summary.md` states that 30+ interviews were conducted and three
companies committed to pilots. Your execution plan lists those as gates G1 and
G2, not started, and your README says they cannot be done by software. That is a
thirty-minute fix and the most expensive thing in this audit to be caught on.

**3. Uzbekistan has mandated real-time-clearance e-invoicing since January 2020.**
Every B2B invoice between registered taxpayers is already issued as signed JSON
through a state platform. Your plan mentions this once, in a table, as a
tailwind — it is the one place where being wrong invalidates the wedge. The
extraction problem does not vanish (paper backlog, waybills, contracts, foreign
suppliers), but it is smaller than $60M and shrinking, and the durable asset you
are building is the 1C posting workflow and the franchisee channel, not the OCR.

## The experiment to run next

**300 real invoices, 15+ distinct suppliers, 3 prospective customers, labelled
independently by the customer's accountant and one hired bookkeeper. Two weeks,
about $300.** Measure four numbers: field accuracy, silent error rate,
line-item row accuracy, and **median accountant seconds per document, with a
stopwatch**. That last one is the number your financial model is missing
entirely: above roughly **7.5 minutes of review per document the product stops
beating manual entry at any volume and any price**, and nobody has measured it.

Run one thing beside it, in the same fortnight: **one week establishing whether
the e-invoice data can be pulled from SoliqOnline via API on a taxpayer's
behalf.** That question decides whether you are a document-AI company or an
accounting-integration company, roughly half this codebase transfers either way,
and it has never been asked.

Fix the three P0s first. Then measure. Do not build anything else until both
experiments have answers.

---

*Confidence in this audit, and the two things I could not verify, are stated at
the end of [01-findings.md](01-findings.md#audit-confidence).*

#!/usr/bin/env python
"""What the LLM escalation actually sends, and what it actually costs.

Workstream 3 asks what leaves the machine. Workstream 5 asks whether
05-financial-model.md's $0.000075 per page for GPT-4o-mini survives contact with
the implementation. Both are answered by building the real request payload and
measuring it.

Run:  backend/.venv/bin/python audit/adversarial/probe_llm_cost.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(ROOT))

from app.services.extract.base import ExtractionContext  # noqa: E402
from app.services.extract.llm import LLMExtractor  # noqa: E402
from app.testing.corpus import add_ocr_noise, random_invoice, render_text  # noqa: E402

# 05-financial-model.md:120-123
MODEL_VISION_PER_PAGE = 0.0015
MODEL_LLM_PER_PAGE = 0.000075
MODEL_COMPUTE_PER_PAGE = 0.0003
MODEL_TOTAL_PER_PAGE = 0.0019

# extract/llm.py:298-300
PRICE_IN_PER_MILLION = 0.15
PRICE_OUT_PER_MILLION = 0.60

# Measured by audit/adversarial/calibration.py on the 2% noise corpus.
MEASURED_ESCALATION_RATE = 0.273


def approximate_tokens(text: str) -> int:
    """Cyrillic and Uzbek Latin tokenise far worse than English under BPE.

    ~2.5 characters per token is a conservative estimate for Cyrillic text in
    the o200k/cl100k vocabularies; English averages ~4.
    """
    return int(len(text) / 2.5)


def main() -> int:
    spec = random_invoice(seed=1234)
    text = add_ocr_noise(render_text(spec, seed=1234), rate=0.02, seed=1234)
    payload = LLMExtractor(api_key="probe").\
        _request_payload(text, ExtractionContext(script_summary={"mixed": True}))

    parts = {message["role"] + f"[{index}]": message["content"]
             for index, message in enumerate(payload["messages"])}
    total_chars = sum(len(value) for value in parts.values())
    prompt_tokens = approximate_tokens(json.dumps(payload, ensure_ascii=False))
    completion_tokens = 400  # the JSON schema the prompt demands, filled in

    print("\n--- What leaves the machine on every escalated document ---\n")
    for name, value in parts.items():
        print(f"  {name:<14} {len(value):>6} chars")
    print(f"  {'TOTAL':<14} {total_chars:>6} chars  "
          f"(~{prompt_tokens:,} prompt tokens at 2.5 chars/token)")

    document_message = payload["messages"][-1]["content"]
    print("\n  The document message is the raw OCR text, verbatim. It contains:")
    for label, value in (
        ("supplier legal name", spec.vendor_name),
        ("supplier STIR", spec.vendor_tin),
        ("buyer legal name", spec.buyer_name),
        ("buyer STIR", spec.buyer_tin),
        ("invoice total", str(spec.total_amount)),
        ("supplier address", spec.vendor_address),
    ):
        # OCR noise may have damaged the string; check a distinctive fragment.
        fragment = str(value)[:12]
        present = fragment in document_message or str(value) in document_message
        print(f"    {label:<22} {'present' if present else 'damaged by noise, still derivable'}")
    print("\n  There is no delimiter, no instruction-hierarchy marker and no "
          "escaping between\n  the system prompt and this attacker-controlled text "
          "(extract/llm.py:193-198).")

    cost_in = prompt_tokens / 1_000_000 * PRICE_IN_PER_MILLION
    cost_out = completion_tokens / 1_000_000 * PRICE_OUT_PER_MILLION
    per_escalated = cost_in + cost_out

    print("\n--- Cost per escalated document ---\n")
    print(f"  prompt tokens (est.)      {prompt_tokens:>10,}")
    print(f"  completion tokens (est.)  {completion_tokens:>10,}")
    print(f"  cost per escalated doc    ${per_escalated:>10.6f}")
    print(f"  model's assumed LLM cost  ${MODEL_LLM_PER_PAGE:>10.6f} per page "
          f"(05-financial-model.md:121)")
    print(f"  ratio                     {per_escalated / MODEL_LLM_PER_PAGE:>10.1f}x "
          "the assumed per-page LLM cost, on the documents that escalate")

    blended = per_escalated * MEASURED_ESCALATION_RATE
    print(f"\n  measured escalation rate  {MEASURED_ESCALATION_RATE:>10.1%} of documents "
          "(2% OCR noise; 0% on clean text)")
    print(f"  blended LLM cost/page     ${blended:>10.6f}")
    print(f"  vs model assumption       ${MODEL_LLM_PER_PAGE:>10.6f}  "
          f"({blended / MODEL_LLM_PER_PAGE:.1f}x)")

    real_total = MODEL_VISION_PER_PAGE + blended + MODEL_COMPUTE_PER_PAGE
    print(f"\n  recomputed COGS per page  ${real_total:>10.6f}  "
          f"vs model's ${MODEL_TOTAL_PER_PAGE:.4f} "
          f"({real_total / MODEL_TOTAL_PER_PAGE:.2f}x)")
    print(f"  at 2,000 pages/month      ${real_total * 2000:>10.2f}/customer "
          f"vs the model's ${MODEL_TOTAL_PER_PAGE * 2000:.2f}")
    print("\n  Conclusion: the LLM line is understated, but it is understated on a "
          "number\n  that is negligible either way. Google Vision at "
          f"${MODEL_VISION_PER_PAGE:.4f}/page is "
          f"{MODEL_VISION_PER_PAGE / real_total:.0%} of the recomputed COGS, and the "
          "code's\n  free pdf_text-first chain is what actually moves it.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

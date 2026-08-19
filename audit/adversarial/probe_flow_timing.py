#!/usr/bin/env python
"""Measure the real upload -> review -> export loop (audit Workstream 6 and 7).

Times the API calls a chief accountant's browser makes for one document, and
counts how many of them the shipped UI actually offers. Machine time is not the
whole story — the human reading time dominates — but it bounds the best case.

Run:  backend/.venv/bin/python audit/adversarial/probe_flow_timing.py
"""

from __future__ import annotations

import os
import statistics
import sys
import tempfile
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(ROOT))

_tmp = Path(tempfile.mkdtemp(prefix="hujjat-flow-"))
os.environ.update({
    "HUJJAT_ENVIRONMENT": "test",
    "HUJJAT_DATABASE_URL": f"sqlite:///{_tmp / 'flow.db'}",
    "HUJJAT_STORAGE_LOCAL_ROOT": str(_tmp / "documents"),
    "HUJJAT_SECRET_KEY": "audit-flow-secret",
    "HUJJAT_QUEUE_BACKEND": "inline",
    "HUJJAT_EXTRACTION_STRATEGY": "rules",
    "HUJJAT_OCR_PROVIDERS": "pdf_text",
    "HUJJAT_LOG_LEVEL": "ERROR",
})

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.testing.corpus import random_invoice, render_pdf  # noqa: E402

BATCH = 20


def main() -> int:
    with TestClient(app) as client:
        tokens = client.post("/api/v1/auth/register", json={
            "email": f"flow-{uuid.uuid4().hex[:8]}@example.uz",
            "password": "juda-kuchli-parol-2026",
            "company_name": "FLOW MChJ",
        }).json()
        head = {"Authorization": f"Bearer {tokens['access_token']}"}

        files = []
        for index in range(BATCH):
            spec = random_invoice(seed=7000 + index)
            files.append(("files", (f"faktura-{index}.pdf",
                                    render_pdf(spec, seed=7000 + index), "application/pdf")))

        started = time.perf_counter()
        upload = client.post("/api/v1/documents/upload", files=files, headers=head)
        upload_ms = (time.perf_counter() - started) * 1000
        accepted = upload.json()["accepted"]
        ids = [item["id"] for item in accepted]
        print(f"\nBatch upload of {BATCH} PDFs: {upload_ms:,.0f} ms wall "
              f"({upload_ms / BATCH:,.0f} ms/document), accepted={len(ids)} "
              f"rejected={len(upload.json()['rejected'])}")

        per_document: list[float] = []
        statuses: dict[str, int] = {}
        for document_id in ids:
            detail = client.get(f"/api/v1/documents/{document_id}", headers=head).json()
            statuses[detail["status"]] = statuses.get(detail["status"], 0) + 1
            if detail.get("processing_ms"):
                per_document.append(detail["processing_ms"])
        print(f"Server-side processing_ms per document: "
              f"median {statistics.median(per_document):,.0f} ms, "
              f"max {max(per_document):,.0f} ms  "
              f"(deep-dive target: < 30 000 ms)")
        print(f"Statuses after processing: {statuses}")

        # The review screen's own network round trips.
        timings: dict[str, float] = {}
        for label, call in (
            ("GET /documents (queue)", lambda: client.get("/api/v1/documents", headers=head)),
            ("GET /documents/{id}", lambda: client.get(f"/api/v1/documents/{ids[0]}", headers=head)),
            ("GET /documents/{id}/file", lambda: client.get(f"/api/v1/documents/{ids[0]}/file", headers=head)),
            ("POST /review (accept)", lambda: client.post(
                f"/api/v1/documents/{ids[0]}/review",
                json={"fields": {}, "accept": True}, headers=head)),
            ("POST /exports/commerceml", lambda: client.post(
                "/api/v1/exports/commerceml", json={"document_ids": ids}, headers=head)),
            ("GET /dashboard", lambda: client.get("/api/v1/dashboard", headers=head)),
        ):
            started = time.perf_counter()
            response = call()
            timings[label] = (time.perf_counter() - started) * 1000
            print(f"  {label:<28} {timings[label]:>8,.0f} ms   HTTP {response.status_code}")

        print(f"\nMachine time on the critical path for one document: "
              f"{timings['GET /documents/{id}'] + timings['GET /documents/{id}/file'] + timings['POST /review (accept)']:,.0f} ms")
        print("Clicks the shipped UI requires per document once the queue is open:")
        print("  1 open document, 1 'Saqlash va tasdiqlash'  = 2 clicks to confirm unchanged")
        print("  + 1 click per corrected field, + 1 export click for the batch")
        print("Line items: rendered read-only (web/app/(app)/documents/[id]/page.tsx:288-298);")
        print("  the API accepts line_items on review but the UI never sends them.")

        dashboard = client.get("/api/v1/dashboard", headers=head).json()
        print(f"\nDashboard after 1 confirmed of {BATCH}: "
              f"minutes_saved={dashboard['minutes_saved_this_month']} "
              f"(counts every non-failed upload at 15 min, not every confirmed one), "
              f"correction_rate={dashboard['correction_rate']}, "
              f"average_confidence={dashboard['average_confidence']}")
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

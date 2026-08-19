#!/usr/bin/env python
"""Empirical tenant-isolation probe (audit Workstream 3).

Registers two companies, uploads a document as A, and then attempts to reach it
as B through every route the API exposes, including the ones the shipped test
suite does not cover: /extractions, /reprocess, /exports/preview, the dashboard
aggregates, and the OCR cache.

Run:  backend/.venv/bin/python audit/adversarial/probe_tenancy.py
"""

from __future__ import annotations

import os
import sys
import tempfile
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(ROOT))

_tmp = Path(tempfile.mkdtemp(prefix="hujjat-audit-"))
os.environ.update({
    "HUJJAT_ENVIRONMENT": "test",
    "HUJJAT_DATABASE_URL": f"sqlite:///{_tmp / 'probe.db'}",
    "HUJJAT_STORAGE_LOCAL_ROOT": str(_tmp / "documents"),
    "HUJJAT_SECRET_KEY": "audit-probe-secret",
    "HUJJAT_QUEUE_BACKEND": "inline",
    "HUJJAT_EXTRACTION_STRATEGY": "rules",
    "HUJJAT_OCR_PROVIDERS": "pdf_text",
    "HUJJAT_LOG_LEVEL": "ERROR",
})

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.testing.corpus import random_invoice, render_pdf  # noqa: E402

PASS = "PASS"
FAIL = "FAIL"
results: list[tuple[str, str, str]] = []


def record(name: str, ok: bool, detail: str) -> None:
    results.append((PASS if ok else FAIL, name, detail))


def register(client: TestClient, company: str) -> dict:
    payload = {
        "email": f"user-{uuid.uuid4().hex[:8]}@example.uz",
        "password": "juda-kuchli-parol-2026",
        "company_name": company,
        "company_tin": "301234567",
    }
    response = client.post("/api/v1/auth/register", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def main() -> int:
    with TestClient(app) as client:
        alpha = register(client, "ALPHA MChJ")
        bravo = register(client, "BRAVO MChJ")
        head_a = {"Authorization": f"Bearer {alpha['access_token']}"}
        head_b = {"Authorization": f"Bearer {bravo['access_token']}"}

        spec = random_invoice(seed=4242)
        pdf = render_pdf(spec, seed=4242)
        upload = client.post(
            "/api/v1/documents/upload",
            files=[("files", ("alpha-secret.pdf", pdf, "application/pdf"))],
            headers=head_a,
        )
        assert upload.status_code == 202, upload.text
        doc_id = upload.json()["accepted"][0]["id"]

        # Confirm A really can see its own document (guards against a false PASS
        # produced by everything 404-ing for everyone).
        own = client.get(f"/api/v1/documents/{doc_id}", headers=head_a)
        record("owner can read own document", own.status_code == 200, f"status={own.status_code}")

        probes = [
            ("GET  /documents/{id}", "get", f"/api/v1/documents/{doc_id}", None),
            ("GET  /documents/{id}/file", "get", f"/api/v1/documents/{doc_id}/file", None),
            ("GET  /documents/{id}/text", "get", f"/api/v1/documents/{doc_id}/text", None),
            ("GET  /documents/{id}/extractions", "get",
             f"/api/v1/documents/{doc_id}/extractions", None),
            ("POST /documents/{id}/review", "post", f"/api/v1/documents/{doc_id}/review",
             {"fields": {"total_amount": "1"}, "accept": True}),
            ("POST /documents/{id}/reprocess", "post",
             f"/api/v1/documents/{doc_id}/reprocess", {}),
            ("DEL  /documents/{id}", "delete", f"/api/v1/documents/{doc_id}", None),
            ("POST /exports/preview", "post", "/api/v1/exports/preview",
             {"document_ids": [doc_id]}),
            ("POST /exports/commerceml", "post", "/api/v1/exports/commerceml",
             {"document_ids": [doc_id]}),
        ]
        for label, method, path, body in probes:
            kwargs = {"headers": head_b}
            if body is not None:
                kwargs["json"] = body
            response = getattr(client, method)(path, **kwargs)
            leaked = response.status_code < 400
            record(f"B blocked from {label}", not leaked,
                   f"status={response.status_code}")

        listing = client.get("/api/v1/documents", headers=head_b).json()
        record("B listing excludes A's document",
               all(item["id"] != doc_id for item in listing["items"]),
               f"total={listing['total']}")

        search = client.get("/api/v1/documents?search=alpha-secret", headers=head_b).json()
        record("B filename search finds nothing of A's", search["total"] == 0,
               f"total={search['total']}")

        dash = client.get("/api/v1/dashboard", headers=head_b).json()
        record("B dashboard counts exclude A", dash["documents_total"] == 0,
               f"documents_total={dash['documents_total']}")

        hist = client.get("/api/v1/exports/history", headers=head_b).json()
        record("B export history excludes A", hist == [], f"rows={len(hist)}")

        users = client.get("/api/v1/auth/users", headers=head_b).json()
        record("B user list excludes A's users", len(users) == 1, f"users={len(users)}")

        # OCR cache: same bytes uploaded by B must not reuse A's OCR row.
        upload_b = client.post(
            "/api/v1/documents/upload",
            files=[("files", ("bravo-copy.pdf", pdf, "application/pdf"))],
            headers=head_b,
        )
        doc_b = upload_b.json()["accepted"][0]["id"]
        text_b = client.get(f"/api/v1/documents/{doc_b}/text", headers=head_b).json()
        record("B's OCR row is not marked reused from A",
               text_b.get("from_cache") is False, f"from_cache={text_b.get('from_cache')}")

        # Storage keys must be partitioned so B's blob path cannot collide with A's.
        detail_a = client.get(f"/api/v1/documents/{doc_id}", headers=head_a).json()
        record("document detail does not expose storage_key",
               "storage_key" not in detail_a, sorted(detail_a)[:6])

        # A token from A must not be usable after being re-signed with a
        # company_id claim pointing at B.
        import jwt  # noqa: PLC0415

        forged = jwt.encode(
            {**jwt.decode(alpha["access_token"], options={"verify_signature": False}),
             "company_id": 2},
            "wrong-key", algorithm="HS256",
        )
        response = client.get("/api/v1/documents",
                              headers={"Authorization": f"Bearer {forged}"})
        record("forged token with wrong signature rejected",
               response.status_code == 401, f"status={response.status_code}")

    failures = [row for row in results if row[0] == FAIL]
    width = max(len(name) for _, name, _ in results)
    print(f"\nTenant isolation probe — {len(results)} checks, {len(failures)} failed\n")
    for status, name, detail in results:
        print(f"  [{status}] {name:<{width}}  {detail}")
    print()
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())

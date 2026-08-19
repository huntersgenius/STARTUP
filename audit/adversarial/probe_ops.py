#!/usr/bin/env python
"""Operational and deployment probes (audit Workstreams 3 and 7).

Three questions the pilot runbook depends on:

  1. Does the documented `docker compose up` deployment leave the JWT signing
     key at the value published in the repository, and can that be exploited?
  2. Is `correction_rate` — which docs/pilot-runbook.md calls "your real
     accuracy" and uses to judge gate G3 — actually an accuracy figure?
  3. Does `GET /ready` report the things that decide whether extraction quality
     is degrading in production?

Run:  backend/.venv/bin/python audit/adversarial/probe_ops.py
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import uuid
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
ROOT = REPO / "backend"
sys.path.insert(0, str(ROOT))

# The exact default the shipped docker-compose.yml uses when the operator does
# not override it (docker-compose.yml:44).
COMPOSE_DEFAULT_SECRET = "change-me-before-any-real-customer"

_tmp = Path(tempfile.mkdtemp(prefix="hujjat-ops-"))
os.environ.update({
    # docker-compose.yml sets HUJJAT_ENVIRONMENT=dev by default, so the
    # production guard in config.validate_production_settings never runs.
    "HUJJAT_ENVIRONMENT": "dev",
    "HUJJAT_SECRET_KEY": COMPOSE_DEFAULT_SECRET,
    "HUJJAT_DATABASE_URL": f"sqlite:///{_tmp / 'ops.db'}",
    "HUJJAT_STORAGE_LOCAL_ROOT": str(_tmp / "documents"),
    "HUJJAT_QUEUE_BACKEND": "inline",
    "HUJJAT_EXTRACTION_STRATEGY": "rules",
    "HUJJAT_OCR_PROVIDERS": "pdf_text",
    "HUJJAT_LOG_LEVEL": "ERROR",
})

import datetime as dt  # noqa: E402

import jwt  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.main import app  # noqa: E402
from app.testing.corpus import random_invoice, render_pdf  # noqa: E402

results: list[tuple[bool, str, str]] = []


def record(ok: bool, name: str, detail: str) -> None:
    results.append((ok, name, detail))


def probe_forged_token() -> None:
    """An attacker who read the repo mints a token for the victim's company."""
    with TestClient(app) as client:
        victim = client.post("/api/v1/auth/register", json={
            "email": f"victim-{uuid.uuid4().hex[:8]}@example.uz",
            "password": "juda-kuchli-parol-2026",
            "company_name": "VICTIM MChJ",
        }).json()
        head = {"Authorization": f"Bearer {victim['access_token']}"}
        spec = random_invoice(seed=31337)
        client.post("/api/v1/documents/upload",
                    files=[("files", ("secret.pdf", render_pdf(spec, seed=31337),
                                      "application/pdf"))],
                    headers=head)

        # No account, no password, no stolen token: just the published default.
        now = dt.datetime.now(dt.UTC)
        forged = jwt.encode(
            {
                "sub": "1",           # the first user in any fresh deployment
                "type": "access",
                "iat": int(now.timestamp()),
                "exp": int((now + dt.timedelta(hours=1)).timestamp()),
                "jti": uuid.uuid4().hex,
            },
            COMPOSE_DEFAULT_SECRET,
            algorithm="HS256",
        )
        attack = {"Authorization": f"Bearer {forged}"}

        me = client.get("/api/v1/auth/me", headers=attack)
        listing = client.get("/api/v1/documents", headers=attack)
        dashboard = client.get("/api/v1/dashboard", headers=attack)

        breached = me.status_code == 200
        record(
            not breached,
            "O1 the compose default secret cannot be used to forge a session",
            f"GET /auth/me -> {me.status_code}"
            + (f" as {me.json().get('email')} (company {me.json().get('company_id')}); "
               f"documents listed: {listing.json().get('total')}; "
               f"dashboard total: {dashboard.json().get('documents_total')}"
               if breached else ""),
        )

        # Is the operator warned at startup? Only if environment == "prod".
        record(
            bool(settings.validate_production_settings()),
            "O2 startup refuses to serve with the published default key",
            f"environment={settings.environment!r}; "
            f"validate_production_settings() -> {settings.validate_production_settings()}; "
            "docker-compose.yml:41 defaults HUJJAT_ENVIRONMENT to 'dev' and "
            "docs/pilot-runbook.md never sets it to 'prod'",
        )


def probe_correction_rate() -> None:
    """docs/pilot-runbook.md:83 calls correction_rate 'the honest accuracy number'."""
    with TestClient(app) as client:
        tokens = client.post("/api/v1/auth/register", json={
            "email": f"rate-{uuid.uuid4().hex[:8]}@example.uz",
            "password": "juda-kuchli-parol-2026",
            "company_name": "RATE MChJ",
        }).json()
        head = {"Authorization": f"Bearer {tokens['access_token']}"}

        for index in range(3):
            spec = random_invoice(seed=8100 + index)
            document_id = client.post(
                "/api/v1/documents/upload",
                files=[("files", (f"r{index}.pdf",
                                  render_pdf(spec, seed=8100 + index), "application/pdf"))],
                headers=head,
            ).json()["accepted"][0]["id"]
            # The accountant changes four fields on every document.
            client.post(f"/api/v1/documents/{document_id}/review", headers=head, json={
                "fields": {
                    "invoice_number": f"CORRECTED-{index}",
                    "vendor_name": "TUZATILGAN MChJ",
                    "buyer_name": "TUZATILGAN XARIDOR MChJ",
                    "contract_number": f"C-{index}",
                },
                "accept": True,
            })

        # Two more documents are uploaded but never opened — the normal state of
        # a queue on a Friday afternoon.
        for index in (3, 4):
            spec = random_invoice(seed=8100 + index)
            client.post(
                "/api/v1/documents/upload",
                files=[("files", (f"r{index}.pdf",
                                  render_pdf(spec, seed=8100 + index), "application/pdf"))],
                headers=head,
            )

        dashboard = client.get("/api/v1/dashboard", headers=head).json()
        rate = dashboard["correction_rate"]
        record(
            0.0 <= rate <= 1.0,
            "O3 correction_rate is a rate (documents corrected / documents confirmed)",
            f"correction_rate={rate} after 3 documents with 4 corrected fields each "
            f"(corrections_this_month={dashboard['corrections_this_month']}, "
            f"confirmed_this_month={dashboard['confirmed_this_month']}); "
            "it counts Correction rows over documents, so it is corrections-per-document, "
            "not accuracy, and cannot be compared to gate G3's 85%",
        )
        record(
            dashboard["minutes_saved_this_month"] == dashboard["confirmed_this_month"] * 15,
            "O4 'time saved' counts only documents a human actually confirmed",
            f"minutes_saved={dashboard['minutes_saved_this_month']} "
            f"documents_this_month={dashboard['documents_this_month']} "
            f"confirmed={dashboard['confirmed_this_month']} — "
            "dashboard.py:115 multiplies uploaded-minus-failed by 15 minutes",
        )


def probe_ready() -> None:
    with TestClient(app) as client:
        ready = client.get("/ready").json()
        keys = sorted(ready.get("checks", {}))
        quality_signals = {"extraction_accuracy", "queue_depth", "needs_review_backlog",
                           "silent_error_rate", "version", "last_processed_at"}
        present = quality_signals & set(keys)
        record(
            bool(present),
            "O5 /ready reports at least one signal about extraction quality or backlog",
            f"checks={keys}; none of {sorted(quality_signals)} present, so an outside "
            "observer cannot tell from /ready whether extraction has degraded",
        )
        record(
            ready.get("status") == "ok",
            "O6 /ready is ok in the documented pilot configuration",
            json.dumps(ready, ensure_ascii=False),
        )

        # Storage writability is the failure that silently kills uploads.
        record(
            "storage_writable" in ready.get("checks", {}),
            "O7 /ready checks that document storage is actually writable",
            f"storage_backend reported as {ready['checks'].get('storage_backend')!r} "
            "but never exercised",
        )


def main() -> int:
    for probe in (probe_forged_token, probe_correction_rate, probe_ready):
        try:
            probe()
        except Exception as exc:
            record(False, f"{probe.__name__} crashed", repr(exc))

    failed = [row for row in results if not row[0]]
    print(f"\nOperational probes — {len(results)} checks, {len(failed)} failed\n")
    for ok, name, detail in results:
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}")
        print(f"         {detail}")
    print()
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())

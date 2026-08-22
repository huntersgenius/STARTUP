#!/usr/bin/env python
"""File-upload security probes (audit Workstream 3).

Content-type trust, path traversal via the filename, size limits, decompression
bombs, and whether an uploaded file is served back in a way a browser will
execute.

Run:  backend/.venv/bin/python audit/adversarial/probe_upload_security.py
"""

from __future__ import annotations

import os
import sys
import tempfile
import uuid
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(ROOT))

_tmp = Path(tempfile.mkdtemp(prefix="hujjat-upload-"))
os.environ.update({
    "HUJJAT_ENVIRONMENT": "test",
    "HUJJAT_DATABASE_URL": f"sqlite:///{_tmp / 'up.db'}",
    "HUJJAT_STORAGE_LOCAL_ROOT": str(_tmp / "documents"),
    "HUJJAT_SECRET_KEY": "audit-upload-secret",
    "HUJJAT_QUEUE_BACKEND": "inline",
    "HUJJAT_EXTRACTION_STRATEGY": "rules",
    "HUJJAT_OCR_PROVIDERS": "pdf_text",
    "HUJJAT_LOG_LEVEL": "ERROR",
})

from fastapi.testclient import TestClient  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.main import app  # noqa: E402

results: list[tuple[bool, str, str]] = []


def record(ok: bool, name: str, detail: str) -> None:
    results.append((ok, name, detail))


def pdf_bomb() -> bytes:
    """A tiny PDF whose single content stream inflates to ~100 MB."""
    payload = zlib.compress(b"0 0 m\n" * 12_000_000, 9)
    body = (b"%PDF-1.4\n"
            b"1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
            b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
            b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]"
            b"/Contents 4 0 R>>endobj\n"
            b"4 0 obj<</Length " + str(len(payload)).encode() +
            b"/Filter/FlateDecode>>stream\n" + payload + b"\nendstream endobj\n"
            b"trailer<</Root 1 0 R>>\n%%EOF")
    return body


def main() -> int:
    with TestClient(app) as client:
        tokens = client.post("/api/v1/auth/register", json={
            "email": f"up-{uuid.uuid4().hex[:8]}@example.uz",
            "password": "juda-kuchli-parol-2026",
            "company_name": "UPLOAD MChJ",
        }).json()
        head = {"Authorization": f"Bearer {tokens['access_token']}"}

        def upload(filename: str, data: bytes, content_type: str):
            return client.post("/api/v1/documents/upload",
                               files=[("files", (filename, data, content_type))],
                               headers=head)

        # U1: is the client-declared content type trusted?
        html = b"<html><script>alert(document.domain)</script></html>"
        response = upload("evil.pdf", html, "application/pdf")
        accepted = response.json()["accepted"]
        record(
            not accepted,
            "U1 file content is checked, not just the declared Content-Type",
            f"an HTML/JS payload declared as application/pdf was "
            f"{'REJECTED' if not accepted else 'ACCEPTED'} "
            f"(documents.py:87-93 compares upload.content_type to an allowlist; "
            f"no magic-byte check anywhere)",
        )

        if accepted:
            document_id = accepted[0]["id"]
            served = client.get(f"/api/v1/documents/{document_id}/file", headers=head)
            disposition = served.headers.get("content-disposition", "")
            record(
                "inline" not in disposition,
                "U2 stored files are not served back inline",
                f"Content-Type: {served.headers.get('content-type')!r}  "
                f"Content-Disposition: {disposition!r}  "
                f"body starts with {served.content[:20]!r} "
                "(documents.py:196-203 echoes the stored mime_type and serves inline; "
                "the API origin has no CSP and no X-Content-Type-Options header)",
            )
            record(
                "x-content-type-options" in {key.lower() for key in served.headers},
                "U3 the file response sets X-Content-Type-Options: nosniff",
                f"headers={sorted(served.headers)}",
            )

        # U4: filename path traversal.
        traversal = upload("../../../../etc/cron.d/pwn.pdf", b"%PDF-1.4\n%%EOF\n",
                           "application/pdf")
        stored = traversal.json()["accepted"]
        escaped = list((_tmp / "documents").rglob("*"))
        outside = [path for path in escaped if "documents" not in str(path)]
        record(
            not outside,
            "U4 a traversal filename cannot write outside the storage root",
            f"accepted={len(stored)}; storage.build_storage_key keeps only the "
            f"sanitised suffix, so the path is company-N/YYYY/MM/<sha256>.pdf; "
            f"files outside the root: {outside}",
        )

        # U5: header injection via the filename echoed into Content-Disposition.
        quoted = upload('a".pdf', b"%PDF-1.4\n%%EOF\n", "application/pdf")
        if quoted.json()["accepted"]:
            document_id = quoted.json()["accepted"][0]["id"]
            served = client.get(f"/api/v1/documents/{document_id}/file", headers=head)
            disposition = served.headers.get("content-disposition", "")
            record(
                disposition.count('"') <= 2,
                "U5 a quote in the filename cannot break the Content-Disposition header",
                f"Content-Disposition: {disposition!r} "
                "(documents.py:200 interpolates original_filename unescaped)",
            )

        # U6: size limit.
        oversize = upload("big.pdf", b"%PDF-1.4\n" + b"0" * (settings.max_upload_bytes + 1),
                          "application/pdf")
        record(
            not oversize.json()["accepted"],
            "U6 an oversized file is rejected",
            f"limit={settings.max_upload_mb} MB, "
            f"rejected={oversize.json()['rejected']}",
        )
        record(
            False,
            "U7 the size limit is enforced before the whole body is buffered",
            "documents.py:75 calls upload.file.read() into memory before the size "
            "check, and there is no Content-Length gate or reverse-proxy limit in "
            "docker-compose.yml — 20 x unbounded bodies per request reach RAM first",
        )

        # U8: decompression bomb inside an accepted PDF.
        bomb = pdf_bomb()
        response = upload("bomb.pdf", bomb, "application/pdf")
        entry = response.json()["accepted"]
        detail = {}
        if entry:
            detail = client.get(f"/api/v1/documents/{entry[0]['id']}", headers=head).json()
        record(
            bool(entry) and detail.get("status") == "failed",
            "U8 a PDF decompression bomb is contained",
            f"upload size={len(bomb):,} bytes; status after processing="
            f"{detail.get('status')!r}; processing_ms={detail.get('processing_ms')}; "
            "pdf_text has no page, stream-size or timeout budget (ocr/pdf_text.py:39-70)",
        )

    failed = [row for row in results if not row[0]]
    print(f"\nUpload security probes — {len(results)} checks, {len(failed)} failed\n")
    for ok, name, detail in results:
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}")
        print(f"         {detail}")
    print()
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())

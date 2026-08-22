#!/usr/bin/env python
"""Money-correctness probes (audit Workstream 2).

Each probe is a concrete input plus the value the invoice actually states, so a
FAIL is a demonstrated wrong number rather than a code-reading opinion.

Run:  backend/.venv/bin/python audit/adversarial/probe_money.py
"""

from __future__ import annotations

import datetime as dt
import sys
import uuid
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(ROOT))

from app.services.export_1c import (  # noqa: E402
    _NAMESPACE,
    Counterparty,
    ExportLineItem,
    build_commerceml,
    build_export_document,
    validate_commerceml,
)
from app.services.extract.base import ExtractionContext  # noqa: E402
from app.services.extract.rules import RuleBasedExtractor  # noqa: E402
from app.services.validate import validate_extraction  # noqa: E402

REVIEW_THRESHOLD = 0.85
results: list[tuple[bool, str, str]] = []


def record(ok: bool, name: str, detail: str) -> None:
    results.append((ok, name, detail))


def extract(text: str):
    context = ExtractionContext()
    result = RuleBasedExtractor().extract(text, context)
    report = validate_extraction(result, vat_rate_percent=float(context.vat_rate_percent))
    return result, report


HEADER = """\
HISOB-FAKTURA
Raqami: 100
Sana: 10.06.2026
Yetkazib beruvchi: "OLTIN VODIY SAVDO" MChJ
STIR: 301006790
Xaridor: "AGROMASH SERVIS" MChJ
STIR: 205000137

№  Tovar (xizmat) nomi  O'lchov birligi  Soni  Narxi          Summa
--------------------------------------------------------------------
"""


# --- M1: negative amounts lose their sign after a label ----------------------
def probe_sign_stripping() -> None:
    text = HEADER + """\
1  Sement M-400         tonna            -3    1 250 000,00   -3 750 000,00

Jami: -3 750 000,00 so'm
QQS: -450 000,00 so'm
Jami QQS bilan: -4 200 000,00 so'm
"""
    result, report = extract(text)
    subtotal = result.value("subtotal")
    vat = result.value("vat_amount")
    total = result.value("total_amount")
    conf = min(result.get(name).confidence
               for name in ("subtotal", "vat_amount", "total_amount"))
    signs_lost = [name for name, value in
                  (("subtotal", subtotal), ("vat_amount", vat), ("total_amount", total))
                  if value is not None and Decimal(str(value)) > 0]
    silent = conf >= REVIEW_THRESHOLD
    record(
        not signs_lost,
        "M1 credit note keeps its negative sign",
        f"subtotal={subtotal} vat={vat} total={total} "
        f"signs_lost={signs_lost} min_conf={conf:.2f} "
        f"{'SILENT (reaches 1C unflagged)' if silent else 'flagged for review'} "
        f"validation_errors={len(report.errors)}",
    )


# --- M2: the same credit note, self-consistent after sign loss ---------------
def probe_sign_stripping_silent() -> None:
    """All three totals lose the sign together, so the arithmetic still balances."""
    text = HEADER + """\
1  Sement M-400         tonna            3     1 250 000,00   3 750 000,00

Jami: -3 750 000,00 so'm
QQS: -450 000,00 so'm
Jami QQS bilan: -4 200 000,00 so'm
"""
    result, report = extract(text)
    total = result.value("total_amount")
    conf = min(result.get(name).confidence
               for name in ("subtotal", "vat_amount", "total_amount"))
    record(
        total is not None and Decimal(str(total)) < 0,
        "M2 credit note total stays negative when all three lines lose the sign",
        f"total={total} min_conf={conf:.2f} balanced={report.checks.get('totals_balance')} "
        f"errors={len(report.errors)} warnings={len(report.warnings)} "
        f"{'SILENT — sign flip reaches 1C with no flag' if conf >= REVIEW_THRESHOLD else 'flagged'}",
    )


# --- M3: legal-article number read as a VAT amount ---------------------------
def probe_article_number_as_vat() -> None:
    text = HEADER.replace(
        "Xaridor:", "QQS to'lovchisi emas (Soliq kodeksi 461-modda)\nXaridor:") + """\
1  Konsalting xizmati   soat             40    250 000,00     10 000 000,00

Jami to'lovga: 10 000 000,00 so'm
"""
    result, _ = extract(text)
    vat = result.value("vat_amount")
    record(
        vat is None,
        "M3 VAT-exempt invoice does not invent a VAT amount",
        f"vat_amount={vat} (source={result.get('vat_amount').source!r})",
    )


# --- M4: currency misread, exported at rate 1 --------------------------------
def probe_currency_and_rate() -> None:
    text = """\
СЧЁТ-ФАКТУРА
Номер: 2044
Дата: 08.02.2026
Поставщик: ООО "АНДИЖАН МОТОРС СЕРВИС"
ИНН: 301036814
Покупатель: ООО "МЕГА БИЛД"
ИНН: 205008056
Валюта: USD

№   Наименование товара   Ед.изм   Кол-во   Цена       Сумма
--------------------------------------------------------------
1   Монитор компьютерный  шт       50       180.00     9 000.00

Итого: 9 000.00 USD
НДС (12%): 1 080.00 USD
Всего к оплате: 10 080.00 USD
"""
    result, _ = extract(text)
    currency = result.value("currency")
    conf = result.get("currency").confidence
    record(
        currency == "USD",
        "M4 USD invoice is recognised as USD",
        f"currency={currency!r} conf={conf:.2f} "
        f"{'SILENT' if conf >= REVIEW_THRESHOLD else 'flagged'}",
    )

    # Force the currency to USD and check what the export writes as the rate.
    result.fields["currency"].value = "USD"
    document = build_export_document(result)
    xml = build_commerceml([document], generated_at=dt.datetime(2026, 8, 19, 12, 0, 0))
    rate = xml.split("<Курс>")[1].split("</Курс>")[0]
    record(
        rate != "1",
        "M4b non-UZS export does not hard-code <Курс>1</Курс>",
        f"Валюта=USD Курс={rate} Сумма={xml.split('<Сумма>')[1].split('</Сумма>')[0]} "
        "(1C converts at this rate, so 10 080 USD posts as 10 080 UZS)",
    )


# --- M5: identifier collision on two different goods with the same name ------
def probe_good_identifier_collision() -> None:
    left = ExportLineItem(index=1, name="Transport xizmati", quantity=Decimal("1"),
                          unit_price=Decimal("1"), amount=Decimal("1"))
    right = ExportLineItem(index=2, name="transport  XIZMATI ", quantity=Decimal("1"),
                           unit_price=Decimal("999999"), amount=Decimal("999999"))
    record(
        left.identifier != right.identifier,
        "M5 two different goods with the same name get different 1C ids",
        f"'{left.name}' -> {left.identifier[:8]}…  "
        f"'{right.name.strip()}' -> {right.identifier[:8]}…  "
        f"{'COLLIDE' if left.identifier == right.identifier else 'distinct'}",
    )


# --- M6: counterparty identity follows an OCR-damaged STIR -------------------
def probe_counterparty_identifier_instability() -> None:
    true_party = Counterparty(name='"OLTIN VODIY SAVDO" MChJ', tin="301006790")
    ocr_damaged = Counterparty(name='"OLTIN VODIY SAVDO" MChJ', tin="301006798")
    renamed = Counterparty(name='"OLTIN VODIY TRADE" MChJ', tin="301006790")
    no_tin_a = Counterparty(name='"OLTIN VODIY SAVDO" MChJ')
    record(
        true_party.identifier == renamed.identifier,
        "M6a a legal rename under the same STIR keeps one 1C counterparty",
        f"same_id={true_party.identifier == renamed.identifier}",
    )
    record(
        true_party.identifier == ocr_damaged.identifier,
        "M6b one wrong digit in the STIR does not create a second counterparty",
        f"301006790 -> {true_party.identifier[:8]}…  "
        f"301006798 -> {ocr_damaged.identifier[:8]}…  "
        f"{'SAME' if true_party.identifier == ocr_damaged.identifier else 'DIFFERENT (duplicate supplier in 1C)'}",
    )
    record(
        no_tin_a.identifier == true_party.identifier,
        "M6c the same supplier keyed by name and by STIR resolves to one id",
        f"name-keyed={no_tin_a.identifier[:8]}…  tin-keyed={true_party.identifier[:8]}…  "
        f"{'same' if no_tin_a.identifier == true_party.identifier else 'DIFFERENT (duplicate when the STIR is unreadable on one invoice)'}",
    )
    record(
        _NAMESPACE.version == 5,
        "M6d the UUID namespace constant is a valid v5 namespace",
        f"namespace={_NAMESPACE} version={_NAMESPACE.version} "
        f"(uuid5 accepts any 16-byte namespace, so this only affects readability)",
    )


# --- M7: STIR validation strength --------------------------------------------
def probe_tin_validation() -> None:
    from app.services.extract.parsers import is_valid_tin  # noqa: PLC0415

    accepted = [value for value in ("000000000", "123456789", "999999999", "301006798")
                if is_valid_tin(value)]
    record(
        len(accepted) < 4,
        "M7 STIR validation rejects at least some structurally impossible numbers",
        f"accepted as valid: {accepted} — the check is len==9 and isdigit only, "
        "so any 9-digit OCR corruption passes",
    )


# --- M8: encoding of the CommerceML file -------------------------------------
def probe_export_encoding() -> None:
    text = HEADER.replace(
        '"OLTIN VODIY SAVDO" MChJ', '"OʻZBEKISTON TEMIR YOʻLLARI" — GʻALABA AJ') + """\
1  Sement M-400         tonna            1     1 250 000,00   1 250 000,00

Jami: 1 250 000,00 so'm
QQS (12%): 150 000,00 so'm
Jami QQS bilan: 1 400 000,00 so'm
"""
    result, _ = extract(text)
    document = build_export_document(result)
    xml = build_commerceml([document], generated_at=dt.datetime(2026, 8, 19, 12, 0, 0))

    declared = xml.split('encoding="')[1].split('"')[0]
    record(declared.lower() in ("windows-1251", "utf-8"),
           "M8a export declares an encoding 1C recognises",
           f"declared={declared}")

    name = xml.split("<Наименование>")[1].split("</Наименование>")[0]
    try:
        name.encode("cp1251")
        lossless = True
        failing = ""
    except UnicodeEncodeError as exc:
        lossless = False
        failing = repr(name[exc.start:exc.end])
    record(
        lossless,
        "M8b supplier name survives a Windows-1251 round trip",
        f"name={name!r} "
        + ("" if lossless else f"first character cp1251 cannot represent: {failing}"),
    )
    record(
        not validate_commerceml(xml),
        "M8c self-validation passes on this document",
        f"problems={validate_commerceml(xml)}",
    )


# --- M9: arithmetic identities validate.py does not check --------------------
def probe_unchecked_identities() -> None:
    # quantity x price != amount on the line, but every total balances.
    text = HEADER + """\
1  Sement M-400         tonna            12    1 250 000,00   15 000 000,00
2  Armatura 12 mm       tonna            10    2 000 000,00   30 000 000,00

Jami: 45 000 000,00 so'm
QQS (12%): 5 400 000,00 so'm
Jami QQS bilan: 50 400 000,00 so'm
"""
    result, report = extract(text)
    # Row 2 states 10 x 2 000 000 = 30 000 000, which is wrong by 10 000 000,
    # yet the subtotal, VAT and total all agree with the stated (wrong) amount.
    row = result.line_items[1]
    row_conf = row.confidence
    record(
        row_conf < REVIEW_THRESHOLD,
        "M9a a line where quantity x price != amount is flagged",
        f"row='{row.description}' qty={row.quantity} price={row.unit_price} "
        f"amount={row.amount} confidence={row_conf:.2f} "
        f"{'flagged' if row_conf < REVIEW_THRESHOLD else 'CONFIDENT'}",
    )
    document_errors = [error["code"] for error in report.errors]
    record(
        "line_arithmetic" in document_errors or any(
            "quantity" in warning["message"] for warning in report.warnings),
        "M9b the validation report names the bad line",
        f"errors={document_errors} warnings={[w['code'] for w in report.warnings]}",
    )

    # Rounding direction: 12% of an odd subtotal.
    odd = HEADER + """\
1  Sement M-400         tonna            1     10 000 005,00  10 000 005,00

Jami: 10 000 005,00 so'm
QQS (12%): 1 200 000,60 so'm
Jami QQS bilan: 11 200 005,60 so'm
"""
    result_odd, report_odd = extract(odd)
    record(
        report_odd.checks.get("vat_rate_plausible") is True,
        "M9c exact 12% VAT on a non-round subtotal passes the rate check",
        f"vat={result_odd.value('vat_amount')} "
        f"checks={report_odd.checks.get('vat_rate_plausible')}",
    )


# --- M10: human review does not re-run validation ----------------------------
def probe_review_revalidation() -> None:
    import os  # noqa: PLC0415
    import tempfile  # noqa: PLC0415

    tmp = Path(tempfile.mkdtemp(prefix="hujjat-money-"))
    os.environ.update({
        "HUJJAT_ENVIRONMENT": "test",
        "HUJJAT_DATABASE_URL": f"sqlite:///{tmp / 'money.db'}",
        "HUJJAT_STORAGE_LOCAL_ROOT": str(tmp / "documents"),
        "HUJJAT_SECRET_KEY": "audit-money-secret",
        "HUJJAT_QUEUE_BACKEND": "inline",
        "HUJJAT_EXTRACTION_STRATEGY": "rules",
        "HUJJAT_OCR_PROVIDERS": "pdf_text",
        "HUJJAT_LOG_LEVEL": "ERROR",
    })
    from fastapi.testclient import TestClient  # noqa: PLC0415

    from app.main import app  # noqa: PLC0415
    from app.testing.corpus import random_invoice, render_pdf  # noqa: PLC0415

    with TestClient(app) as client:
        tokens = client.post("/api/v1/auth/register", json={
            "email": f"money-{uuid.uuid4().hex[:8]}@example.uz",
            "password": "juda-kuchli-parol-2026",
            "company_name": "AUDIT MChJ",
        }).json()
        head = {"Authorization": f"Bearer {tokens['access_token']}"}
        spec = random_invoice(seed=909)
        document_id = client.post(
            "/api/v1/documents/upload",
            files=[("files", ("m.pdf", render_pdf(spec, seed=909), "application/pdf"))],
            headers=head,
        ).json()["accepted"][0]["id"]

        # The accountant fat-fingers the total: one extra zero.
        bad_total = str(spec.total_amount * 10)
        reviewed = client.post(
            f"/api/v1/documents/{document_id}/review",
            json={"fields": {"total_amount": bad_total}, "accept": True},
            headers=head,
        ).json()
        checks = (reviewed.get("validation") or {}).get("checks", {})
        errors = (reviewed.get("validation") or {}).get("errors", [])
        record(
            checks.get("totals_balance") is False or bool(errors),
            "M10a a typo during human review is re-checked against the arithmetic",
            f"stored total={reviewed['fields']['total_amount']['value']} "
            f"(document states {spec.total_amount}) "
            f"totals_balance={checks.get('totals_balance')} errors={len(errors)} "
            f"overall_confidence={reviewed['overall_confidence']}",
        )

        export = client.post("/api/v1/exports/preview",
                             json={"document_ids": [document_id]}, headers=head).json()
        exported_total = export["xml"].split("<Сумма>")[1].split("</Сумма>")[0]
        record(
            exported_total != f"{Decimal(bad_total):.2f}",
            "M10b the mistyped total does not reach the 1C file",
            f"exported Сумма={exported_total} document states {spec.total_amount} "
            f"self-check problems={export['problems']}",
        )


def main() -> int:
    for probe in (
        probe_sign_stripping,
        probe_sign_stripping_silent,
        probe_article_number_as_vat,
        probe_currency_and_rate,
        probe_good_identifier_collision,
        probe_counterparty_identifier_instability,
        probe_tin_validation,
        probe_export_encoding,
        probe_unchecked_identities,
        probe_review_revalidation,
    ):
        try:
            probe()
        except Exception as exc:  # a crashing probe is itself a result
            record(False, f"{probe.__name__} crashed", repr(exc))

    failed = [row for row in results if not row[0]]
    print(f"\nMoney-correctness probes — {len(results)} checks, {len(failed)} failed\n")
    for ok, name, detail in results:
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}")
        print(f"         {detail}")
    print()
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())

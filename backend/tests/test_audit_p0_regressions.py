"""FAILING TESTS — P0 data-integrity defects found by the post-execution audit.

These are left in the repository deliberately failing (audit working style: "if
you find a P0 security or data-integrity defect, write the failing test that
proves it and leave the test in the repository, failing, so it cannot be
forgotten"). Each one demonstrates a wrong money value that reaches the 1C
export with confidence ABOVE the 0.85 review threshold, i.e. with no human
ever being asked to look at it.

Delete a test only by fixing the defect it describes.

Evidence and analysis: audit/01-findings.md (F-01, F-02, F-04).
"""

from __future__ import annotations

from decimal import Decimal

from app.services.export_1c import build_commerceml, build_export_document
from app.services.extract.base import ExtractionContext
from app.services.extract.rules import RuleBasedExtractor
from app.services.pipeline import REVIEW_THRESHOLD
from app.services.validate import validate_extraction

CREDIT_NOTE = """\
QAYTARMA HISOB-FAKTURA
Raqami: 214-Q
Sana: 30.06.2026
Yetkazib beruvchi: "OLTIN VODIY SAVDO" MChJ
STIR: 301006790
Xaridor: "AGROMASH SERVIS" MChJ
STIR: 205000137

Asos: 12.06.2026 dagi 4471-son hisob-faktura bo'yicha tovar qaytarildi

№  Tovar (xizmat) nomi  O'lchov birligi  Soni  Narxi          Summa
--------------------------------------------------------------------
1  Sement M-400         tonna            3     1 250 000,00   3 750 000,00

Jami: -3 750 000,00 so'm
QQS: -450 000,00 so'm
Jami QQS bilan: -4 200 000,00 so'm
"""

USD_INVOICE = """\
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


def _extract(text: str):
    context = ExtractionContext()
    result = RuleBasedExtractor().extract(text, context)
    report = validate_extraction(result, vat_rate_percent=float(context.vat_rate_percent))
    return result, report


def test_credit_note_keeps_its_negative_sign() -> None:
    result, report = _extract(CREDIT_NOTE)

    subtotal = Decimal(str(result.value("subtotal")))
    vat = Decimal(str(result.value("vat_amount")))
    total = Decimal(str(result.value("total_amount")))

    # The document says -3 750 000,00 / -450 000,00 / -4 200 000,00.
    assert subtotal == Decimal("-3750000.00")
    assert vat == Decimal("-450000.00")
    assert total == Decimal("-4200000.00")

    # And if the sign is ever lost, the loss must at minimum be visible.
    assert not report.errors or all(
        result.get(name).confidence < REVIEW_THRESHOLD
        for name in ("subtotal", "vat_amount", "total_amount")
    )


def test_credit_note_sign_loss_is_currently_silent() -> None:
    """Documents the blast radius of F-01: the wrong values look perfectly healthy.

    This test PASSES today, unlike the three around it. It pins the exact
    current behaviour so that a fix cannot half-solve the problem by only
    lowering confidence while still exporting a positive number. Once F-01 is
    fixed this test must be deleted along with the defect.
    """
    result, report = _extract(CREDIT_NOTE)

    assert Decimal(str(result.value("total_amount"))) == Decimal("4200000.00")
    assert report.checks["totals_balance"] is True
    assert not report.errors
    assert not report.warnings
    assert min(result.get(name).confidence
               for name in ("subtotal", "vat_amount", "total_amount")) >= REVIEW_THRESHOLD

    document = build_export_document(result)
    xml = build_commerceml([document])
    assert "<Сумма>4200000.00</Сумма>" in xml  # 1C would post a sale, not a return


def test_usd_invoice_is_not_silently_classified_as_uzs() -> None:
    result, _ = _extract(USD_INVOICE)
    entry = result.get("currency")
    assert entry.value == "USD", (
        f"currency={entry.value!r} at confidence {entry.confidence:.2f}; "
        "a 10 080 USD invoice posts to 1C as 10 080 UZS"
    )


def test_non_base_currency_export_carries_a_real_exchange_rate() -> None:
    result, _ = _extract(USD_INVOICE)
    result.fields["currency"].value = "USD"
    xml = build_commerceml([build_export_document(result)])

    rate = xml.split("<Курс>")[1].split("</Курс>")[0]
    assert rate != "1", (
        "Валюта=USD with Курс=1 tells 1C that one US dollar equals one soʻm"
    )

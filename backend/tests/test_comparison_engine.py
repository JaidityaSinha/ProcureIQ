from app.schemas.quotation import Evidence, ExtractedField, QuotationItem, VendorQuotation
from app.services.comparison_engine import compare_quotations
from app.services.financial_validator import parse_amount


def field(value):
    return ExtractedField(value=value)


def quotation(vendor, number, total, delivery, payment, warranty, items):
    return VendorQuotation(
        vendor_name=field(vendor), quotation_number=field(number), quotation_date=field(None),
        validity=field(None), currency=field("INR"), items=items,
        subtotal=field(None), tax=field(None), total_amount=field(total),
        delivery_time=field(delivery), payment_terms=field(payment), warranty=field(warranty),
        exclusions=[],
    )


def item(description, quantity, unit, price, total):
    return QuotationItem(
        description=field(description), quantity=field(quantity), unit=field(unit),
        unit_price=field(price), total_price=field(total),
    )


def test_reordered_equivalent_items_match_and_compare_prices():
    first = quotation("Sample", "SIS/118", "3953000", "12-14 weeks", "30% advance", "24 months", [
        item("Main LT switchgear panel 415 V 2500 A Form 4b", "2", "Nos", "850000", "1700000"),
        item("Power distribution panel 415 V 1600 A", "3", "Nos", "420000", "1260000"),
        item("Automatic power factor correction panel 500 kVAr", "1", "Nos", "390000", "390000"),
    ])
    second = quotation("Delta", "DES/204", "4017900", "10-12 weeks", "20% advance", "30 months", [
        item("APFC panel 500 kVAr", "1", "Nos", "410000", "410000"),
        item("Main LT switchgear panel 415 V 2500 A Form 4b", "2", "Nos", "890000", "1780000"),
        item("Power distribution panel 415 V 1600 A", "3", "Nos", "405000", "1215000"),
    ])

    result = compare_quotations([first, second])

    assert len(result.item_comparisons) == 3
    assert all(row.status == "matched" for row in result.item_comparisons)
    assert result.financial_comparison.total_amount_difference == 64900
    assert result.commercial_comparisons[0].parsed_values == {0: "12-14 weeks", 1: "10-12 weeks"}
    assert result.commercial_comparisons[1].parsed_values == {0: "30", 1: "20"}
    assert result.commercial_comparisons[2].parsed_values == {0: "24 months", 1: "30 months"}
    assert [row.unit_price_difference for row in result.item_comparisons] == [40000, 15000, 20000]
    assert [row.line_total_difference for row in result.item_comparisons] == [80000, 45000, 20000]


def test_dissimilar_items_are_not_silently_matched():
    left = quotation("A", "1", None, None, None, None, [item("Copper cable 10 sq mm", "1", "roll", None, None)])
    right = quotation("B", "2", None, None, None, None, [item("APFC panel 500 kVAr", "1", "Nos", None, None)])

    result = compare_quotations([left, right])

    assert len(result.item_comparisons) == 2
    assert all(row.status == "unmatched" for row in result.item_comparisons)
    assert all(row.line_total_difference is None for row in result.item_comparisons)


def test_missing_price_and_different_units_are_reported():
    left = quotation("A", "1", None, None, None, None, [item("Distribution board", "1", "unit", None, None)])
    right = quotation("B", "2", None, None, None, None, [item("Distribution board", "1", "set", "20", "20")])
    result = compare_quotations([left, right])

    row = result.item_comparisons[0]
    assert row.status == "matched"
    assert row.line_total_difference is None
    assert "Units differ" in row.price_comparison_note


def test_requires_two_quotations():
    quotation_one = quotation("A", "1", None, None, None, None, [])
    try:
        compare_quotations([quotation_one])
    except ValueError as error:
        assert "At least two" in str(error)
    else:
        raise AssertionError("Expected ValueError")


def test_parse_amount_accepts_indian_currency_format():
    assert parse_amount("₹8,50,000") == 850000


def test_comparison_preserves_item_evidence():
    evidence = Evidence(page_number=2, supporting_text="Panel 415 V")
    first = quotation("A", "1", "100", "10 weeks", "10% advance", "24 months", [
        QuotationItem(description=ExtractedField(value="Panel 415 V", evidence=evidence), quantity=field("1"), unit=field("each"), unit_price=field("50"), total_price=field("50"))
    ])
    second = quotation("B", "2", "100", "10 weeks", "10% advance", "24 months", [
        item("Panel 415 V", "1", "each", "50", "50")
    ])
    result = compare_quotations([first, second])
    assert result.item_comparisons[0].sources[0].description_evidence.page_number == 2

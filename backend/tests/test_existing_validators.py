from app.schemas.quotation import Evidence, ExtractedField
from app.services.evidence_validator import validate_evidence
from app.services.financial_validator import validate_financials
from test_analysis_and_repository import field, quotation


def test_evidence_validator_flags_invalid_page_and_mismatched_text():
    quote = quotation()
    quote.vendor_name = ExtractedField(value="Vendor A", evidence=Evidence(page_number=3, supporting_text="Vendor A"))
    quote.quotation_number = ExtractedField(value="Q-1", evidence=Evidence(page_number=1, supporting_text="wrong snippet"))
    errors = validate_evidence(quote, [{"page_number": 1, "text": "Q-1 Vendor A"}])
    assert any("Invalid page number 3" in error for error in errors)
    assert any("Supporting text and extracted value not found" in error for error in errors)


def test_financial_validator_detects_line_and_subtotal_errors():
    quote = quotation()
    quote.items[0].total_price = field("90")
    quote.subtotal = field("110")
    errors = validate_financials(quote)
    assert any("line total" in error.lower() for error in errors)
    assert any("Subtotal mismatch" in error for error in errors)


def test_financial_validator_distinguishes_missing_money_values():
    quote = quotation()
    quote.tax = field(None)
    quote.items[0].unit_price = field(None)
    errors = validate_financials(quote)
    assert any("Tax amount is missing or invalid" in error for error in errors)

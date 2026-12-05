import pymupdf as fitz

from fastapi.testclient import TestClient

from app.schemas.analysis import RequirementItem, RiskPolicy
from app.schemas.quotation import Evidence, ExtractedField, QuotationItem, VendorQuotation
from app.services.analysis_engine import assess_compliance, assess_risks
from app.services import repository


def field(value, evidence=None):
    return ExtractedField(value=value, evidence=evidence)


def quotation(vendor="Vendor A"):
    evidence = Evidence(page_number=1, supporting_text="415 V 2500 A Form 4b")
    return VendorQuotation(
        vendor_name=field(vendor), quotation_number=field("Q-1"), quotation_date=field(None),
        validity=field(None), currency=field("INR"),
        items=[QuotationItem(description=field("Main LT switchgear panel 415 V 2500 A Form 4b", evidence),
                             quantity=field("1"), unit=field("Nos"), unit_price=field("100"), total_price=field("100"))],
        subtotal=field("100"), tax=field("18"), total_amount=field("118"),
        delivery_time=field("20-24 weeks", Evidence(page_number=1, supporting_text="20-24 weeks")),
        payment_terms=field("45% advance", Evidence(page_number=1, supporting_text="45% advance")),
        warranty=field("12 months", Evidence(page_number=1, supporting_text="12 months")),
        exclusions=[field("Cable termination excluded", Evidence(page_number=1, supporting_text="Cable termination excluded"))],
    )


def test_compliance_reports_supported_match_and_preserves_evidence():
    requirements = [RequirementItem(requirement_id="R-1", description="Main LT switchgear panel, 415 V, 2500 A, Form 4b", attributes={"voltage": "415 V", "current": "2500 A"})]
    result = assess_compliance([quotation()], requirements)
    finding = result.findings[0]
    assert finding.status == "compliant"
    assert finding.evidence_page == 1


def test_compliance_marks_explicit_attribute_conflict_non_compliant():
    quote = quotation()
    quote.items[0].description = field("Main LT switchgear panel 400 V 1600 A Form 2b", Evidence(page_number=2, supporting_text="400 V 1600 A Form 2b"))
    requirements = [RequirementItem(requirement_id="R-1", description="Main LT switchgear panel", attributes={"voltage": "415 V", "current": "2500 A"})]
    finding = assess_compliance([quote], requirements).findings[0]
    assert finding.status == "non_compliant"


def test_risk_engine_flags_advance_delivery_warranty_and_exclusion():
    result = assess_risks([quotation()], [{"financial": ["subtotal mismatch"]}], RiskPolicy(max_advance_percent=30, max_delivery_weeks=16, minimum_warranty_months=18))
    assert {finding.risk for finding in result.findings} >= {"high_advance", "delivery_duration", "warranty_below_policy", "quotation_exclusion", "financial_validation"}


def test_repository_round_trip_and_saved_comparison_endpoint(monkeypatch, tmp_path):
    db_path = tmp_path / "procureiq.sqlite3"
    monkeypatch.setenv("PROCUREIQ_DB_PATH", str(db_path))
    repository.init_db()
    first = repository.save_document("one.pdf", "extracted", quotation=quotation().model_dump(mode="json"))
    second_quote = quotation("Vendor B")
    second_quote.quotation_number = field("Q-2")
    second = repository.save_document("two.pdf", "extracted", quotation=second_quote.model_dump(mode="json"))

    assert repository.get_document(first)["quotation"]["vendor_name"]["value"] == "Vendor A"
    import main
    with TestClient(main.app) as client:
        result = client.post("/api/v1/quotations/compare", json={"document_ids": [first, second]})
        assert result.status_code == 200, result.text
        comparison = result.json()
        assert comparison["financial_comparison"]["total_amount_difference"] == "0"
        assert client.get(f"/api/v1/comparisons/{comparison['comparison_id']}").status_code == 200
        listed = client.get("/api/v1/quotations")
        assert listed.status_code == 200
        assert {row["vendor_name"] for row in listed.json()} == {"Vendor A", "Vendor B"}
        requirement = {"requirement_id": "R1", "description": "Main LT switchgear panel 415 V 2500 A Form 4b", "attributes": {"voltage": "415 V"}}
        compliance = client.post("/api/v1/quotations/compliance", json={"document_ids": [first], "requirements": [requirement]})
        assert compliance.status_code == 200, compliance.text
        assert compliance.json()["findings"][0]["status"] == "compliant"
        risk = client.post("/api/v1/quotations/risks", json={"document_ids": [first]})
        assert risk.status_code == 200, risk.text
        assert client.get(f"/api/v1/analyses/{risk.json()['analysis_id']}").status_code == 200
        assert client.delete(f"/api/v1/quotations/{second}").status_code == 204
        assert client.get(f"/api/v1/quotations/{second}").status_code == 404
        assert client.get(f"/api/v1/comparisons/{comparison['comparison_id']}").status_code == 200


def test_pdf_extraction_endpoint_uses_mocked_ai_and_persists(monkeypatch, tmp_path):
    monkeypatch.setenv("PROCUREIQ_DB_PATH", str(tmp_path / "extract.sqlite3"))
    import main
    monkeypatch.setattr(main, "extract_quotation", lambda pages: quotation())
    pdf = fitz.open()
    page = pdf.new_page()
    page.insert_text((72, 72), "Vendor A 415 V 2500 A Form 4b 20-24 weeks 45% advance 12 months")
    payload = pdf.tobytes()
    pdf.close()
    with TestClient(main.app) as client:
        response = client.post("/api/v1/quotations/extract", files={"file": ("mock.pdf", payload, "application/pdf")})
        assert response.status_code == 200, response.text
        document_id = response.json()["document_id"]
        saved = client.get(f"/api/v1/quotations/{document_id}")
        assert saved.status_code == 200
        assert saved.json()["quotation"]["vendor_name"]["value"] == "Vendor A"

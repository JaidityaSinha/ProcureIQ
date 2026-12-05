"""MCP tools for an Amber-style specialist handoff."""

import json

from mcp.server import MCPServer

from app.schemas.analysis import RequirementItem, RiskPolicy
from app.schemas.quotation import VendorQuotation
from app.services.analysis_engine import assess_compliance, assess_risks
from app.services.comparison_engine import compare_quotations
from app.services import repository


server = MCPServer("ProcureIQ Construction Procurement Specialist")
repository.init_db()


def _load_documents(document_ids: list[str]):
    quotations, checks = [], []
    for document_id in document_ids:
        document = repository.get_document(document_id)
        if not document or not document["quotation"]:
            raise ValueError(f"No extracted quotation found for document {document_id}.")
        quotations.append(VendorQuotation.model_validate(document["quotation"]))
        checks.append({
            "financial": (document.get("financial_validation") or {}).get("errors", []),
            "evidence": (document.get("evidence_validation") or {}).get("errors", []),
        })
    return quotations, checks


@server.tool()
def list_extracted_quotations() -> list[dict]:
    """List saved extracted vendor quotations with their document IDs."""
    return [row for row in repository.list_documents() if row["status"] == "extracted"]


@server.tool()
def compare_vendor_quotations(document_ids: list[str]) -> dict:
    """Compare saved quotations, preserving matching uncertainty and evidence."""
    if len(document_ids) < 2:
        raise ValueError("Provide at least two document IDs.")
    quotations, checks = _load_documents(document_ids)
    result = compare_quotations(quotations).model_dump(mode="json")
    for document_id, check in zip(document_ids, checks):
        result["validation_warnings"].extend(
            f"{document_id}: {name}: {warning}"
            for name in ("evidence", "financial")
            for warning in check.get(name, [])
        )
    repository.save_result("comparisons", result)
    return result


@server.tool()
def check_technical_compliance(document_ids: list[str], requirements_json: str) -> dict:
    """Check saved bids against JSON requirements [{requirement_id,description,attributes}]."""
    requirements = [RequirementItem.model_validate(value) for value in json.loads(requirements_json)]
    quotations, _ = _load_documents(document_ids)
    result = assess_compliance(quotations, requirements).model_dump(mode="json")
    repository.save_result("analyses", result)
    return result


@server.tool()
def flag_procurement_risks(document_ids: list[str], policy_json: str = "{}") -> dict:
    """Flag policy-driven commercial risks for saved quotations."""
    quotations, checks = _load_documents(document_ids)
    policy = RiskPolicy.model_validate_json(policy_json)
    result = assess_risks(quotations, checks, policy).model_dump(mode="json")
    repository.save_result("analyses", result)
    return result


if __name__ == "__main__":
    server.run(transport="stdio")

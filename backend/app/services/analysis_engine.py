"""Explainable, deterministic compliance and commercial risk checks."""

import re
from difflib import SequenceMatcher
from uuid import uuid4

from app.schemas.analysis import (
    ComplianceFinding, ComplianceResult, RequirementItem, RiskFinding,
    RiskPolicy, RiskResult,
)
from app.schemas.quotation import VendorQuotation
from app.services.comparison_engine import _parse_advance, _parse_delivery


def _field_text(field):
    return field.value if field and field.value else None


def _norm(text):
    text = (text or "").lower()
    text = re.sub(r"\bapfc\b", "automatic power factor correction", text)
    return " ".join(re.findall(r"[a-z0-9.]+", text))


def _similarity(a, b):
    left, right = _norm(a), _norm(b)
    return SequenceMatcher(None, left, right).ratio() if left and right else 0


def _check_attributes(attributes: dict[str, str], source_text: str | None):
    source = source_text or ""
    compact_source = re.sub(r"[^a-z0-9.]", "", source.lower())
    missing = False
    contradicted = False
    for key, value in attributes.items():
        expected = re.sub(r"[^a-z0-9.]", "", str(value).lower())
        if expected and expected in compact_source:
            continue
        missing = True
        key_text = key.lower()
        if "voltage" in key_text or re.search(r"\d\s*v\b", str(value), re.I):
            unit = "v"
        elif "current" in key_text or re.search(r"\d\s*a\b", str(value), re.I):
            unit = "a"
        elif "capacity" in key_text or re.search(r"kva?r", str(value), re.I):
            unit = "kvar?"
        elif "form" in key_text:
            unit = "form"
        else:
            unit = None
        if unit:
            if unit == "form":
                source_values = re.findall(r"\bform\s*[a-z0-9]+\b", source, re.I)
                expected_value = re.search(r"\bform\s*[a-z0-9]+\b", str(value), re.I)
                if source_values and expected_value and all(
                    re.sub(r"\s+", "", found.lower()) != re.sub(r"\s+", "", expected_value.group().lower())
                    for found in source_values
                ):
                    contradicted = True
                continue
            source_values = re.findall(rf"\b\d+(?:\.\d+)?\s*{unit}\b", source, re.I)
            expected_value = re.search(rf"\d+(?:\.\d+)?\s*{unit}\b", str(value), re.I)
            if source_values and expected_value and all(
                re.sub(r"\s+", "", found.lower()) != re.sub(r"\s+", "", expected_value.group().lower())
                for found in source_values
            ):
                contradicted = True
    return not missing, contradicted


def _earliest_delivery_weeks(value: str | None) -> float | None:
    if not value:
        return None
    match = re.search(r"(\d+(?:\.\d+)?)(?:-(\d+(?:\.\d+)?))?\s*(weeks?|days?|months?)", value, re.I)
    if not match:
        return None
    amount = float(match.group(1))
    unit = match.group(3).lower()
    if unit.startswith("day"):
        return amount / 7
    if unit.startswith("month"):
        return amount * 52 / 12
    return amount


def assess_compliance(quotations: list[VendorQuotation], requirements: list[RequirementItem]) -> ComplianceResult:
    findings = []
    for quotation in quotations:
        vendor = _field_text(quotation.vendor_name)
        for requirement in requirements:
            ranked = sorted(
                ((_similarity(requirement.description, _field_text(item.description)), index, item)
                 for index, item in enumerate(quotation.items)), reverse=True, key=lambda row: row[0]
            )
            score, item_index, item = ranked[0] if ranked else (0, None, None)
            description = _field_text(item.description) if item else None
            evidence = item.description.evidence if item else None
            attrs_present, attrs_contradicted = _check_attributes(requirement.attributes, description)
            if score >= 0.84 and (not requirement.attributes or attrs_present):
                status = "compliant"
                rationale = "A strongly matching quotation description contains all stated required attributes."
            elif score >= 0.55:
                contradicted = attrs_contradicted
                status = "non_compliant" if contradicted else "unclear"
                rationale = "Extracted text contradicts a required numeric attribute." if contradicted else "A related item was found, but extracted evidence does not establish every required attribute."
            else:
                status = "unclear"
                rationale = "No reliable corresponding line item was found; absence from extracted text is not proof of non-compliance."
            findings.append(ComplianceFinding(
                requirement_id=requirement.requirement_id, requirement=requirement.description,
                vendor_name=vendor, status=status, rationale=rationale,
                quotation_item_index=item_index if score >= 0.55 else None,
                source_description=description if score >= 0.55 else None,
                evidence_page=evidence.page_number if evidence and score >= 0.55 else None,
                evidence_text=evidence.supporting_text if evidence and score >= 0.55 else None,
            ))
    counts = {name: sum(f.status == name for f in findings) for name in ("compliant", "non_compliant", "unclear")}
    summary = f"Compliance review: {counts['compliant']} compliant, {counts['non_compliant']} non-compliant, {counts['unclear']} unclear findings."
    return ComplianceResult(
        analysis_id=str(uuid4()), findings=findings, summary=summary,
        limitations=["Results cover only extracted quotation text.", "Unclear findings require human review; missing specifications are not treated as failures."],
    )


def assess_risks(quotations: list[VendorQuotation], policies: list[dict], policy: RiskPolicy) -> RiskResult:
    findings = []
    for quotation, checks in zip(quotations, policies):
        vendor = _field_text(quotation.vendor_name)
        terms = _field_text(quotation.payment_terms)
        advance = _parse_advance(terms)
        payment = quotation.payment_terms.evidence
        if advance is not None and policy.max_advance_percent is not None and float(advance) > policy.max_advance_percent:
            findings.append(RiskFinding(
                vendor_name=vendor, risk="high_advance", severity="high" if float(advance) > 50 else "medium",
                explanation=f"Advance payment is {advance}%, above the configured {policy.max_advance_percent}% limit.",
                source_text=terms, evidence_page=payment.page_number if payment else None,
                evidence_text=payment.supporting_text if payment else None,
            ))
        delivery_text = _field_text(quotation.delivery_time)
        delivery = _parse_delivery(delivery_text)
        if delivery and policy.max_delivery_weeks is not None:
            weeks = _earliest_delivery_weeks(delivery)
            if weeks is not None and weeks > policy.max_delivery_weeks:
                evidence = quotation.delivery_time.evidence
                findings.append(RiskFinding(
                    vendor_name=vendor, risk="delivery_duration", severity="high" if weeks > policy.max_delivery_weeks * 1.5 else "medium",
                    explanation=f"Earliest stated delivery is approximately {weeks:.1f} weeks, beyond the configured {policy.max_delivery_weeks}-week limit.",
                    source_text=delivery_text, evidence_page=evidence.page_number if evidence else None,
                    evidence_text=evidence.supporting_text if evidence else None,
                ))
        warranty_text = _field_text(quotation.warranty)
        if policy.minimum_warranty_months is not None and warranty_text:
            durations = re.findall(r"(\d+(?:\.\d+)?)\s*(years?|months?)", warranty_text, re.I)
            months = [float(n) * (12 if unit.lower().startswith("year") else 1) for n, unit in durations]
            if months and min(months) < policy.minimum_warranty_months:
                evidence = quotation.warranty.evidence
                findings.append(RiskFinding(
                    vendor_name=vendor, risk="warranty_below_policy", severity="medium",
                    explanation=f"The shortest stated warranty period is {min(months):g} months, below the configured {policy.minimum_warranty_months:g}-month minimum.",
                    source_text=warranty_text, evidence_page=evidence.page_number if evidence else None,
                    evidence_text=evidence.supporting_text if evidence else None,
                ))
        for exclusion in quotation.exclusions:
            text = _field_text(exclusion)
            if text:
                findings.append(RiskFinding(
                    vendor_name=vendor, risk="quotation_exclusion", severity="medium",
                    explanation="The vendor explicitly lists an exclusion that should be checked against project scope.",
                    source_text=text,
                    evidence_page=exclusion.evidence.page_number if exclusion.evidence else None,
                    evidence_text=exclusion.evidence.supporting_text if exclusion.evidence else None,
                ))
        for warning in checks.get("financial", []):
            findings.append(RiskFinding(
                vendor_name=vendor, risk="financial_validation",
                severity="medium" if "missing" in warning.lower() or "invalid" in warning.lower() else "high",
                explanation=f"Financial validation reported: {warning}", source_text=None,
            ))
        missing = [key for key in ("payment_terms", "delivery_time", "warranty") if not _field_text(getattr(quotation, key))]
        for key in missing:
            findings.append(RiskFinding(
                vendor_name=vendor, risk="missing_commercial_term", severity="medium",
                explanation=f"{key.replace('_', ' ').capitalize()} was not present in the extracted quotation.",
            ))
    summary = f"Risk review identified {len(findings)} finding(s) across {len(quotations)} quotation(s). Findings are rule-based flags for review, not a vendor ranking."
    return RiskResult(analysis_id=str(uuid4()), findings=findings, summary=summary, policy=policy)

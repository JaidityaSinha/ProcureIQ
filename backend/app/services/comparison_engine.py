"""Deterministic, evidence-preserving comparison of extracted quotations."""

import re
from decimal import Decimal
from difflib import SequenceMatcher
from uuid import uuid4

from app.schemas.comparison import (
    ComparedValue, FieldComparison, FinancialComparison, ItemComparison,
    ItemReference, PriceComparison, QuotationComparison, VendorFinancials,
    VendorReference,
)
from app.schemas.quotation import VendorQuotation
from app.services.financial_validator import parse_amount


def _value(field) -> str | None:
    return field.value if field and field.value is not None else None


def _normalise_description(value: str | None) -> str:
    text = (value or "").lower()
    text = re.sub(r"\bapfc\b", "automatic power factor correction", text)
    text = re.sub(r"\bswitch\s*gear\b", "switchgear", text)
    text = text.replace("kvar", " kvar ").replace("kva", " kva ")
    text = re.sub(r"[^a-z0-9.]+", " ", text)
    words = [word for word in text.split() if word not in {"the", "and", "with", "of", "for"}]
    return " ".join(words)


def _similarity(left: str | None, right: str | None) -> float:
    a, b = _normalise_description(left), _normalise_description(right)
    if not a or not b:
        return 0.0
    seq = SequenceMatcher(None, a, b).ratio()
    aa, bb = set(a.split()), set(b.split())
    overlap = 2 * len(aa & bb) / (len(aa) + len(bb))
    return max(seq, overlap)


def _technical_conflict(left: str | None, right: str | None) -> bool:
    # A shared product name is not enough when explicit ratings contradict.
    pattern = re.compile(r"\b\d+(?:\.\d+)?\s*(?:v|a|ka|kva|kvar|kw|mm2)\b", re.I)
    lvals = {re.sub(r"\s+", "", x.lower()) for x in pattern.findall(left or "")}
    rvals = {re.sub(r"\s+", "", x.lower()) for x in pattern.findall(right or "")}
    return bool(lvals and rvals and lvals.isdisjoint(rvals))


def _item_groups(quotations: list[VendorQuotation]):
    """Greedy one-to-one grouping; weak candidates stay reviewable/unmatched."""
    groups: list[list[tuple[int, int, object]]] = []
    for vendor_idx, quotation in enumerate(quotations):
        for item_idx, item in enumerate(quotation.items):
            description = _value(item.description)
            best = None
            best_score = 0.0
            for group_idx, group in enumerate(groups):
                if any(v == vendor_idx for v, _, _ in group):
                    continue
                anchor = _value(group[0][2].description)
                score = _similarity(description, anchor)
                if score > best_score:
                    best, best_score = group_idx, score
            if best is not None and best_score >= 0.70 and not _technical_conflict(
                description, _value(groups[best][0][2].description)
            ):
                groups[best].append((vendor_idx, item_idx, item))
            else:
                groups.append([(vendor_idx, item_idx, item)])
    return groups


def _decimal(field) -> Decimal | None:
    return parse_amount(_value(field))


def _currency_code(value: str | None) -> str | None:
    if not value:
        return None
    normalized = value.strip().lower()
    if any(token in normalized for token in ("inr", "₹", "rs", "rupee")):
        return "INR"
    if "usd" in normalized or normalized == "$":
        return "USD"
    if "eur" in normalized or "€" in normalized:
        return "EUR"
    if "gbp" in normalized or "£" in normalized:
        return "GBP"
    return normalized.upper()


def _parse_delivery(text: str | None) -> str | None:
    if not text:
        return None
    match = re.search(r"(\d+(?:\.\d+)?)\s*(?:-|to|\u2013|\u2014)\s*(\d+(?:\.\d+)?)\s*(weeks?|days?|months?)", text, re.I)
    if match:
        return f"{match.group(1)}-{match.group(2)} {match.group(3).lower()}"
    match = re.search(r"(\d+(?:\.\d+)?)\s*(weeks?|days?|months?)", text, re.I)
    return f"{match.group(1)} {match.group(2).lower()}" if match else None


def _parse_advance(text: str | None) -> str | None:
    if not text:
        return None
    match = re.search(r"(\d+(?:\.\d+)?)\s*%\s*(?:advance|on order|with order)", text, re.I)
    if match:
        return match.group(1)
    match = re.search(r"(?:advance|on order|with order)\D{0,12}(\d+(?:\.\d+)?)\s*%", text, re.I)
    return match.group(1) if match else None


def compare_quotations(quotations: list[VendorQuotation]) -> QuotationComparison:
    if len(quotations) < 2:
        raise ValueError("At least two quotations are required for comparison.")

    vendors = [VendorReference(vendor_index=i, vendor_name=_value(q.vendor_name), quotation_number=_value(q.quotation_number)) for i, q in enumerate(quotations)]
    missing: list[str] = []
    warnings: list[str] = []
    uncertainties: list[str] = []

    for i, q in enumerate(quotations):
        if not q.items:
            missing.append(f"Vendor {i}: no line items were extracted.")
        for name in ("currency", "subtotal", "tax", "total_amount", "delivery_time", "payment_terms", "warranty"):
            if _value(getattr(q, name)) is None:
                missing.append(f"Vendor {i}: {name} is missing.")

    item_comparisons = []
    for group_num, group in enumerate(_item_groups(quotations), start=1):
        descriptions = [_value(item.description) for _, _, item in group]
        pair_scores = [_similarity(descriptions[0], d) for d in descriptions[1:]]
        score = min(pair_scores) if pair_scores else None
        conflicts = any(_technical_conflict(descriptions[0], d) for d in descriptions[1:])
        status = "matched" if len(group) > 1 and score is not None and score >= 0.82 and not conflicts else (
            "possible_match" if len(group) > 1 else "unmatched"
        )
        review = status != "matched"
        rationale = (
            "Normalised descriptions and technical attributes are strongly aligned."
            if status == "matched" else
            "Description similarity suggests a possible match; confirm technical equivalence."
            if status == "possible_match" else
            "No sufficiently similar item was found in another quotation."
        )
        sources, prices = [], []
        for vendor_idx, item_idx, item in group:
            sources.append(ItemReference(
                vendor_index=vendor_idx, item_index=item_idx,
                description=_value(item.description),
                description_evidence=item.description.evidence,
            ))
            prices.append(PriceComparison(
                vendor=vendors[vendor_idx], quantity=_value(item.quantity), unit=_value(item.unit),
                unit_price=_decimal(item.unit_price), line_total=_decimal(item.total_price),
            ))
        comparable = status == "matched" and len(prices) == len(group)
        currencies = {_currency_code(_value(quotations[p.vendor.vendor_index].currency)) for p in prices}
        units = {re.sub(r"\s+", "", (p.unit or "").lower()) for p in prices}
        quantities = {parse_amount(p.quantity) for p in prices}
        note = None
        unit_difference = unit_percentage = line_difference = line_percentage = None
        totals = [p.line_total for p in prices]
        unit_prices = [p.unit_price for p in prices]
        if len(currencies) != 1 or None in currencies:
            comparable = False
            note = "Currencies differ or are missing; price values are not directly comparable."
        elif len(quantities) != 1:
            note = "Quantities differ; compare line totals with care."
        if comparable and len(totals) >= 2 and all(v is not None for v in totals):
            line_difference = max(totals) - min(totals)
            line_low = min(totals)
            line_percentage = line_difference / line_low * Decimal("100") if line_low else None
        elif comparable:
            note = "One or more line totals are unavailable."
        if comparable and len(units) == 1 and len(unit_prices) >= 2 and all(v is not None for v in unit_prices):
            unit_difference = max(unit_prices) - min(unit_prices)
            unit_low = min(unit_prices)
            unit_percentage = unit_difference / unit_low * Decimal("100") if unit_low else None
        elif comparable and len(units) != 1:
            note = "Units differ; unit prices are not directly comparable."
        elif comparable and any(v is None for v in unit_prices):
            note = "One or more unit prices are unavailable."
        if status == "possible_match":
            uncertainties.append(f"Item group {group_num} needs human confirmation: {rationale}")
        item_comparisons.append(ItemComparison(
            group_id=f"item-{group_num}", status=status, rationale=rationale,
            similarity=round(score, 4) if score is not None else None,
            human_review_needed=review, sources=sources, prices=prices,
            unit_price_difference=unit_difference, unit_price_percentage_difference=unit_percentage,
            line_total_difference=line_difference, line_total_percentage_difference=line_percentage,
            price_comparison_note=note,
        ))

    commercial = []
    for field_name in ("delivery_time", "payment_terms", "warranty", "exclusions", "validity"):
        values = []
        for idx, quotation in enumerate(quotations):
            fields = getattr(quotation, field_name)
            if isinstance(fields, list):
                for field in fields:
                    values.append(ComparedValue(vendor=vendors[idx], value=_value(field), evidence=field.evidence))
            else:
                values.append(ComparedValue(vendor=vendors[idx], value=_value(fields), evidence=fields.evidence))
        parsed = {}
        note = None
        if field_name == "delivery_time":
            parsed = {i: _parse_delivery(_value(q.delivery_time)) for i, q in enumerate(quotations)}
            note = "Parsed durations preserve ranges; units may differ."
        elif field_name == "payment_terms":
            parsed = {i: _parse_advance(_value(q.payment_terms)) for i, q in enumerate(quotations)}
            note = "Parsed advance percentages where explicitly stated."
        elif field_name == "warranty":
            parsed = {
                i: "; ".join(re.findall(r"\d+(?:\.\d+)?\s*(?:years?|months?)", _value(q.warranty) or "", re.I)) or None
                for i, q in enumerate(quotations)
            }
            note = "Parsed stated warranty durations; triggering conditions remain in the source text."
        commercial.append(FieldComparison(field=field_name, values=values, parsed_values=parsed, note=note))

    financial_vendors = [VendorFinancials(
        vendor=vendors[i], currency=_value(q.currency), subtotal=_decimal(q.subtotal),
        tax=_decimal(q.tax), total_amount=_decimal(q.total_amount),
    ) for i, q in enumerate(quotations)]
    currencies = {_currency_code(_value(q.currency)) for q in quotations}
    totals = [v.total_amount for v in financial_vendors]
    total_diff = max(totals) - min(totals) if len(currencies) == 1 and None not in currencies and None not in totals else None
    note = None if total_diff is not None else "Totals are not comparable because currency differs or a value is missing."
    if len(currencies) > 1 or None in currencies:
        warnings.append("Quotation totals use different or missing currencies.")
    if any(v is None for v in totals):
        warnings.append("One or more quotation totals are unavailable.")
    cheapest = min((v for v in financial_vendors if v.total_amount is not None), key=lambda v: v.total_amount, default=None)
    summary = "Comparison generated from extracted quotation data; matching and commercial terms may need review."
    if cheapest and total_diff is not None:
        summary += f" {cheapest.vendor.vendor_name or 'One vendor'} has the lowest stated total; the total spread is {total_diff} {cheapest.currency}."
    if any(item.status != "matched" for item in item_comparisons):
        summary += " Some line items are unmatched or require human confirmation."

    return QuotationComparison(
        comparison_id=str(uuid4()), vendors=vendors, item_comparisons=item_comparisons,
        commercial_comparisons=commercial, financial_comparison=FinancialComparison(
            vendors=financial_vendors, total_amount_difference=total_diff, note=note,
        ), missing_information=missing, matching_uncertainties=uncertainties,
        validation_warnings=warnings, summary=summary,
    )


from decimal import Decimal, InvalidOperation
import re

from app.schemas.quotation import VendorQuotation


def parse_amount(value: str | None) -> Decimal | None:
    """Convert formatted monetary strings into Decimal values."""

    if value is None:
        return None

    try:
        cleaned = re.sub(r"(?i)\bINR\b|\bRs\.?", "", value)
        cleaned = cleaned.replace("\u20b9", "").replace(",", "").strip()
        return Decimal(cleaned)
    except (InvalidOperation, ValueError):
        return None


def validate_financials(
        quotation: VendorQuotation
) -> list[str]:

    errors = []

    calculated_subtotal = Decimal("0")
    can_calculate_subtotal = True

    # 1. Validate individual line items
    for index, item in enumerate(quotation.items):

        quantity = parse_amount(item.quantity.value)
        unit_price = parse_amount(item.unit_price.value)
        total_price = parse_amount(item.total_price.value)

        # Check whether sufficient information exists
        if quantity is None or unit_price is None:
            can_calculate_subtotal = False
            continue

        calculated_total = quantity * unit_price

        # Validate line total
        if total_price is None:
            errors.append(
                f"Item {index + 1}: Line total is missing or invalid."
            )
        elif calculated_total != total_price:
            errors.append(
                f"Item {index + 1}: Expected line total "
                f"{calculated_total}, but extracted "
                f"{total_price}."
            )

        calculated_subtotal += calculated_total

    # 2. Validate subtotal
    extracted_subtotal = parse_amount(quotation.subtotal.value)

    if extracted_subtotal is None:
        errors.append("Subtotal is missing or invalid.")

    elif can_calculate_subtotal:
        if calculated_subtotal != extracted_subtotal:
            errors.append(
                f"Subtotal mismatch: Expected {calculated_subtotal}, "
                f"but extracted {extracted_subtotal}."
            )

    # 3. Validate tax and grand total
    tax = parse_amount(quotation.tax.value)
    grand_total = parse_amount(quotation.total_amount.value)

    if tax is None:
        errors.append("Tax amount is missing or invalid.")

    if grand_total is None:
        errors.append("Grand total is missing or invalid.")

    if (
            extracted_subtotal is not None
            and tax is not None
            and grand_total is not None
    ):
        calculated_grand_total = extracted_subtotal + tax

        if calculated_grand_total != grand_total:
            errors.append(
                f"Grand total mismatch: Expected "
                f"{calculated_grand_total}, but extracted "
                f"{grand_total}."
            )

    return errors

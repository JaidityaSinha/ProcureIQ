
import re

from app.schemas.quotation import VendorQuotation


def normalize_text(text: str) -> str:
    """Normalize whitespace for reliable text comparison."""
    return re.sub(r"\s+", " ", text).strip()


def validate_evidence(
        quotation: VendorQuotation,
        pages: list[dict]
) -> list[str]:

    errors = []

    # Map page numbers to their extracted text
    page_map = {
        page["page_number"]: page["text"]
        for page in pages
    }

    def check_field(field, field_name):

        # Missing values must not have evidence
        if field.value is None:
            if field.evidence is not None:
                errors.append(
                    f"{field_name}: Evidence exists but value is missing."
                )
            return

        # Every extracted value must have evidence
        if field.evidence is None:
            errors.append(
                f"{field_name}: Extracted value has no evidence."
            )
            return

        page_number = field.evidence.page_number

        # Verify page number
        if page_number not in page_map:
            errors.append(
                f"{field_name}: Invalid page number {page_number}."
            )
            return

        page_text = page_map[page_number]

        supporting_text = field.evidence.supporting_text.strip()

        normalized_page = normalize_text(page_text)
        normalized_evidence = normalize_text(supporting_text)

        # Evidence must not be empty
        if not supporting_text:
            errors.append(
                f"{field_name}: Supporting evidence is empty."
            )
            return

        # Primary check: supporting text must exist on the page
        if normalized_evidence in normalized_page:
            return

        # Fallback for table cells where headers and values
        # are separated in the PDF's extracted text.
        extracted_value = normalize_text(field.value)

        if extracted_value and extracted_value in normalized_page:

            # Replace inaccurate evidence with the exact value
            field.evidence.supporting_text = field.value

        else:
            errors.append(
                f"{field_name}: Supporting text and extracted "
                f"value not found on page {page_number}."
            )

    # Validate quotation-level fields
    for field_name, field in quotation:
        if field_name in {"items", "exclusions"}:
            continue

        check_field(field, field_name)

    # Validate individual quotation line items
    for index, item in enumerate(quotation.items):

        for field_name, field in item:
            check_field(
                field,
                f"items[{index}].{field_name}"
            )

    # Validate exclusions
    for index, exclusion in enumerate(quotation.exclusions):
        check_field(
            exclusion,
            f"exclusions[{index}]"
        )

    return errors

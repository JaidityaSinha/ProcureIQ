from typing import Optional

from pydantic import BaseModel, Field


class Evidence(BaseModel):
    page_number: int
    supporting_text: str


class ExtractedField(BaseModel):
    value: Optional[str] = None
    evidence: Optional[Evidence] = None
    confidence: Optional[float] = Field(
        default=None,
        ge=0,
        le=1
    )


class QuotationItem(BaseModel):
    description: ExtractedField
    quantity: ExtractedField
    unit: ExtractedField
    unit_price: ExtractedField
    total_price: ExtractedField


class VendorQuotation(BaseModel):
    vendor_name: ExtractedField
    quotation_number: ExtractedField
    quotation_date: ExtractedField
    validity: ExtractedField

    currency: ExtractedField

    items: list[QuotationItem] = Field(
        default_factory=list
    )

    subtotal: ExtractedField
    tax: ExtractedField
    total_amount: ExtractedField

    delivery_time: ExtractedField
    payment_terms: ExtractedField
    warranty: ExtractedField

    exclusions: list[ExtractedField] = Field(
        default_factory=list
    )

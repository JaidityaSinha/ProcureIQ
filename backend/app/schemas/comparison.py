from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.schemas.quotation import Evidence, VendorQuotation


class VendorReference(BaseModel):
    vendor_index: int
    vendor_name: str | None = None
    quotation_number: str | None = None


class ItemReference(BaseModel):
    vendor_index: int
    item_index: int
    description: str | None = None
    description_evidence: Evidence | None = None


class ComparedValue(BaseModel):
    vendor: VendorReference
    value: str | None
    evidence: Evidence | None = None


class PriceComparison(BaseModel):
    vendor: VendorReference
    quantity: str | None
    unit: str | None
    unit_price: Decimal | None
    line_total: Decimal | None


class ItemComparison(BaseModel):
    group_id: str
    status: Literal["matched", "possible_match", "unmatched"]
    rationale: str
    similarity: float | None = Field(default=None, ge=0, le=1)
    human_review_needed: bool
    sources: list[ItemReference]
    prices: list[PriceComparison]
    unit_price_difference: Decimal | None = None
    unit_price_percentage_difference: Decimal | None = None
    line_total_difference: Decimal | None = None
    line_total_percentage_difference: Decimal | None = None
    price_comparison_note: str | None = None


class FieldComparison(BaseModel):
    field: str
    values: list[ComparedValue]
    parsed_values: dict[int, str | None] = Field(default_factory=dict)
    note: str | None = None


class VendorFinancials(BaseModel):
    vendor: VendorReference
    currency: str | None
    subtotal: Decimal | None
    tax: Decimal | None
    total_amount: Decimal | None


class FinancialComparison(BaseModel):
    vendors: list[VendorFinancials]
    total_amount_difference: Decimal | None = None
    note: str | None = None


class QuotationComparison(BaseModel):
    comparison_id: str
    vendors: list[VendorReference]
    item_comparisons: list[ItemComparison]
    commercial_comparisons: list[FieldComparison]
    financial_comparison: FinancialComparison
    missing_information: list[str]
    matching_uncertainties: list[str]
    validation_warnings: list[str]
    summary: str


class ComparisonRequest(BaseModel):
    quotations: list[VendorQuotation] | None = Field(default=None, min_length=2, max_length=20)
    document_ids: list[str] | None = Field(default=None, min_length=2, max_length=20)

    @model_validator(mode="after")
    def exactly_one_source(self):
        if bool(self.quotations) == bool(self.document_ids):
            raise ValueError("Provide either quotations or document_ids.")
        return self

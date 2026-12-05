from typing import Literal

from pydantic import BaseModel, Field


class RequirementItem(BaseModel):
    requirement_id: str
    description: str
    attributes: dict[str, str] = Field(default_factory=dict)


class ComplianceRequest(BaseModel):
    document_ids: list[str] = Field(min_length=1, max_length=20)
    requirements: list[RequirementItem] = Field(min_length=1, max_length=100)


class ComplianceFinding(BaseModel):
    requirement_id: str
    requirement: str
    vendor_name: str | None
    status: Literal["compliant", "non_compliant", "unclear"]
    rationale: str
    quotation_item_index: int | None = None
    source_description: str | None = None
    evidence_page: int | None = None
    evidence_text: str | None = None


class ComplianceResult(BaseModel):
    analysis_id: str
    kind: Literal["compliance"] = "compliance"
    findings: list[ComplianceFinding]
    summary: str
    limitations: list[str]


class RiskPolicy(BaseModel):
    max_advance_percent: float | None = Field(default=30, ge=0, le=100)
    max_delivery_weeks: float | None = Field(default=16, gt=0)
    minimum_warranty_months: float | None = Field(default=None, ge=0)


class RiskRequest(BaseModel):
    document_ids: list[str] = Field(min_length=1, max_length=20)
    policy: RiskPolicy = Field(default_factory=RiskPolicy)


class RiskFinding(BaseModel):
    vendor_name: str | None
    risk: str
    severity: Literal["low", "medium", "high"]
    explanation: str
    source_text: str | None = None
    evidence_page: int | None = None
    evidence_text: str | None = None


class RiskResult(BaseModel):
    analysis_id: str
    kind: Literal["risk"] = "risk"
    findings: list[RiskFinding]
    summary: str
    policy: RiskPolicy

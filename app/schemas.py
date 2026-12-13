from typing import List, Literal, Optional
from pydantic import BaseModel, Field


class ClientProfileContext(BaseModel):
    name: str = "General Freelance Baseline"
    tech_stack: str = ""
    standard_timeline: str = ""
    agency_rules: str = ""


class AuditRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=12000)
    profile: Optional[ClientProfileContext] = None


class ConfirmedItem(BaseModel):
    label: str
    detail: str
    quote: str
    verified: bool = False
    needs_review: bool = False


class FlaggedItem(BaseModel):
    item: str
    reason: str
    quote: Optional[str] = None
    locked_status: Literal["To be confirmed"] = "To be confirmed"


class ClarificationQuestion(BaseModel):
    question: str
    priority: Literal["must_answer", "confirm_later"] = "must_answer"
    related_to: str = ""


class ScopeBoundaryMatrix(BaseModel):
    in_scope: List[str] = Field(default_factory=list)
    out_of_scope: List[str] = Field(default_factory=list)
    needs_sign_off: List[str] = Field(default_factory=list)


class MissingSpecItem(BaseModel):
    category: Literal["Design & Assets", "Tech & Integrations", "Timeline & Budget", "Access & Approvals"] = "Tech & Integrations"
    gap: str
    blocking_question: str
    quote: Optional[str] = None


class AssumptionRiskItem(BaseModel):
    assumption: str
    risk_if_assumed: str
    quote: Optional[str] = None
    has_verbatim_quote: bool = False


class DependencyTriggerItem(BaseModel):
    trigger: str
    depends_on: str
    scope_impact: str
    quote: Optional[str] = None


class ClientClarificationDraft(BaseModel):
    must_answer_first: List[str] = Field(default_factory=list)
    confirm_later: List[str] = Field(default_factory=list)
    ready_message: str = ""


class AuditResult(BaseModel):
    short_summary: str
    confirmed_brief: List[ConfirmedItem] = Field(default_factory=list)
    deliverables_checklist: List[ConfirmedItem] = Field(default_factory=list)
    unclear_or_missing: List[FlaggedItem] = Field(default_factory=list)
    clarification_questions: List[ClarificationQuestion] = Field(default_factory=list)
    suggestions: List[ConfirmedItem] = Field(default_factory=list)
    scope_matrix: ScopeBoundaryMatrix = Field(default_factory=ScopeBoundaryMatrix)
    missing_specs: List[MissingSpecItem] = Field(default_factory=list)
    assumption_risks: List[AssumptionRiskItem] = Field(default_factory=list)
    dependency_triggers: List[DependencyTriggerItem] = Field(default_factory=list)
    clarification_draft: ClientClarificationDraft = Field(default_factory=ClientClarificationDraft)
    verified_quote_count: int = 0
    locked_count: int = 0
    downgraded_count: int = 0
    review_gate_count: int = 0

import re
from typing import List, Literal, Optional
from pydantic import BaseModel, Field, model_validator

TBC = "To be confirmed"


class ClientProfileContext(BaseModel):
    name: str = "General Freelance Baseline"
    tech_stack: str = ""
    standard_timeline: str = ""
    agency_rules: List[str] = Field(default_factory=list)


class AuditRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=12000)
    profile: Optional[ClientProfileContext] = None


class AIItem(BaseModel):
    topic: str
    category: Literal["brief", "deliverable"] = "brief"
    verdict: str = "clear"
    quote: Optional[str] = None
    reason: str = ""
    question: Optional[str] = None
    priority: int = 1


class AISuggestion(BaseModel):
    text: str
    category: Literal["brief", "deliverable"] = "brief"
    quote: Optional[str] = None
    reason: str = ""


class AIEvaluation(BaseModel):
    summary: str = ""
    items: List[AIItem] = Field(default_factory=list)
    suggestions: List[AISuggestion] = Field(default_factory=list)


class AuditFinding(BaseModel):
    topic: str
    category: Literal["brief", "deliverable"]
    status: Literal["confirmed", "unclear", "missing"]
    quote: Optional[str] = None
    quote_verified: bool = False
    reason: str = ""


class EditableItem(BaseModel):
    id: str
    label: str
    value: str = TBC
    status: Literal["to_confirm", "draft", "confirmed"] = "to_confirm"
    locked: bool = True
    quote: Optional[str] = None

    @model_validator(mode="after")
    def validate_lock_rules(self) -> "EditableItem":
        if self.status == "confirmed":
            raise ValueError("Confirmed status is not allowed prior to explicit sign-off.")
        if self.status == "to_confirm" or not (self.quote or "").strip():
            self.value = TBC
            self.locked = True
        else:
            self.locked = False
        return self


class ClarificationQuestion(BaseModel):
    topic: str
    question: str
    rank: int = 1
    priority: Literal["must_answer", "confirm_later"] = "must_answer"


class GuardrailReport(BaseModel):
    verified_quotes: int = 0
    downgraded: int = 0
    locked_items: int = 0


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
    short_summary: str = ""
    audit: List[AuditFinding] = Field(default_factory=list)
    brief: List[EditableItem] = Field(default_factory=list)
    checklist: List[EditableItem] = Field(default_factory=list)
    questions: List[ClarificationQuestion] = Field(default_factory=list)
    suggestions: List[EditableItem] = Field(default_factory=list)
    report: GuardrailReport = Field(default_factory=GuardrailReport)
    scope_matrix: ScopeBoundaryMatrix = Field(default_factory=ScopeBoundaryMatrix)
    missing_specs: List[MissingSpecItem] = Field(default_factory=list)
    assumption_risks: List[AssumptionRiskItem] = Field(default_factory=list)
    dependency_triggers: List[DependencyTriggerItem] = Field(default_factory=list)
    clarification_draft: ClientClarificationDraft = Field(default_factory=ClientClarificationDraft)

    @property
    def verified_quote_count(self) -> int:
        return self.report.verified_quotes

    @property
    def locked_count(self) -> int:
        return self.report.locked_items

    @property
    def review_gate_count(self) -> int:
        return self.report.downgraded + sum(1 for a in self.assumption_risks if not a.has_verbatim_quote)

AuditResponse = AuditResult


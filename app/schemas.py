"""Pydantic v2 models. AI* models are the (lenient) shape Gemini returns;
everything else is strict and enforces the "To be confirmed" lock."""
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

TBC = "To be confirmed"
Category = Literal["brief", "deliverable"]
AIVerdict = Literal["clear", "vague", "ambiguous", "inaccurate", "missing"]


# ---- Gemini structured-output shape ---------------------------------------
class AIItem(BaseModel):
    topic: str
    category: Category
    verdict: AIVerdict
    quote: Optional[str] = None  # copied verbatim from the request when present
    reason: str
    question: Optional[str] = None
    priority: int = Field(3, ge=1, le=5)  # 5 = ask first


class AISuggestion(BaseModel):
    text: str
    category: Category
    quote: Optional[str] = None  # request text that motivates the suggestion


class AIEvaluation(BaseModel):
    summary: str
    items: list[AIItem] = Field(default_factory=list)
    suggestions: list[AISuggestion] = Field(default_factory=list)


# ---- Strict app models -----------------------------------------------------
class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ClientProfileContext(Strict):
    name: str = Field(default="General", max_length=120)
    tech_stack: str = Field(default="", max_length=300)
    standard_timeline: str = Field(default="", max_length=300)
    agency_rules: list[str] = Field(default_factory=list, max_length=20)


class AuditRequest(Strict):
    text: str = Field(max_length=8000)
    profile: Optional[ClientProfileContext] = None

    @field_validator("text")
    @classmethod
    def _not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Paste a client request to audit.")
        return v


class AuditItem(Strict):
    topic: str
    category: Category
    status: Literal["confirmed", "unclear", "missing"]
    verdict: Optional[AIVerdict] = None
    quote: Optional[str] = None
    quote_verified: bool = False
    reason: str

    @model_validator(mode="after")
    def _confirmed_needs_verified_quote(self):
        if self.status == "confirmed" and not (self.quote and self.quote_verified):
            raise ValueError("Confirmed items require a verified verbatim quote.")
        return self


class RankedQuestion(Strict):
    rank: int
    topic: str
    question: str


class EditableItem(Strict):
    id: str
    label: str
    value: str
    status: Literal["confirmed", "to_confirm"]
    source_quote: Optional[str] = None
    locked: bool = False

    @model_validator(mode="after")
    def _lock(self):
        if self.status == "to_confirm":
            self.value, self.locked = TBC, True
        elif not self.source_quote:
            raise ValueError("Confirmed items require a source quote.")
        return self


class Suggestion(Strict):
    id: str
    text: str
    category: Category
    quote: Optional[str] = None
    value: Literal["To be confirmed"] = TBC  # suggestions are never scope


class Downgrade(Strict):
    topic: str
    reason: str


class GuardrailReport(Strict):
    verified_quotes: int
    locked_items: int
    downgraded: list[Downgrade]
    dropped_suggestions: int


class AuditResponse(Strict):
    summary: str
    audit: list[AuditItem]
    questions: list[RankedQuestion]
    suggestions: list[Suggestion]
    brief: list[EditableItem]
    checklist: list[EditableItem]
    guardrail: GuardrailReport
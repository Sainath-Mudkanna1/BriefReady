import re
import unicodedata
from typing import Optional

from app.schemas import (
    AIEvaluation,
    AuditItem,
    AuditResponse,
    Downgrade,
    EditableItem,
    GuardrailReport,
    RankedQuestion,
    Suggestion,
    TBC,
)

_CURLY_MAP = str.maketrans({
    "\u2018": "'",
    "\u2019": "'",
    "\u201c": '"',
    "\u201d": '"',
})


def normalize(text: Optional[str]) -> str:
    if not text:
        return ""
    s = unicodedata.normalize("NFKC", text).translate(_CURLY_MAP)
    return re.sub(r"\s+", " ", s).strip()


def verify_quote(quote: Optional[str], raw_text: str) -> bool:
    if not quote or not quote.strip():
        return False
    norm_quote = normalize(quote)
    norm_raw = normalize(raw_text)
    if not norm_quote or not norm_raw:
        return False
    return norm_quote in norm_raw


def _slug_id(prefix: str, topic: str, idx: int) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", topic.lower()).strip("-")
    return f"{prefix}-{slug or idx}-{idx}"


def apply_guardrails(raw_text: str, evaluation: AIEvaluation) -> AuditResponse:
    audit_items: list[AuditItem] = []
    brief_items: list[EditableItem] = []
    checklist_items: list[EditableItem] = []
    downgraded: list[Downgrade] = []
    question_candidates: list[tuple[int, int, str, str]] = []

    verified_quotes = 0

    for idx, ai_item in enumerate(evaluation.items, start=1):
        has_quote = verify_quote(ai_item.quote, raw_text)
        clean_quote = ai_item.quote if has_quote else None
        if has_quote:
            verified_quotes += 1

        if ai_item.verdict == "clear" and has_quote:
            audit_items.append(
                AuditItem(
                    topic=ai_item.topic,
                    category=ai_item.category,
                    status="confirmed",
                    quote=clean_quote,
                    quote_verified=True,
                    reason=ai_item.reason,
                )
            )
            ed = EditableItem(
                id=_slug_id(ai_item.category, ai_item.topic, idx),
                label=ai_item.topic,
                value=clean_quote,
                status="confirmed",
                source_quote=clean_quote,
                locked=False,
            )
            is_confirmed = True
        else:
            if ai_item.verdict == "clear" and not has_quote:
                status = "unclear"
                reason = f"{ai_item.reason} (Downgraded: no verified verbatim quote in request.)"
                downgraded.append(
                    Downgrade(
                        topic=ai_item.topic,
                        reason="Clear verdict downgraded because quote was missing or not found verbatim.",
                    )
                )
            elif ai_item.verdict == "missing":
                status = "missing"
                reason = ai_item.reason
            else:
                # Preserves Gemini's semantic verdict (vague, ambiguous, inaccurate)
                status = "unclear"
                reason = ai_item.reason

            audit_items.append(
                AuditItem(
                    topic=ai_item.topic,
                    category=ai_item.category,
                    status=status,
                    quote=clean_quote,
                    quote_verified=has_quote,
                    reason=reason,
                )
            )
            ed = EditableItem(
                id=_slug_id(ai_item.category, ai_item.topic, idx),
                label=ai_item.topic,
                value=TBC,
                status="to_confirm",
                source_quote=clean_quote,
                locked=True,
            )
            is_confirmed = False

        if ai_item.category == "deliverable":
            checklist_items.append(ed)
        else:
            brief_items.append(ed)

        if not is_confirmed:
            q_text = (ai_item.question or "").strip() or f"Can you clarify: {ai_item.topic}?"
            question_candidates.append((ai_item.priority, idx, ai_item.topic, q_text))

    suggestions: list[Suggestion] = []
    dropped_suggestions = 0
    for s_idx, sug in enumerate(evaluation.suggestions, start=1):
        if verify_quote(sug.quote, raw_text):
            suggestions.append(
                Suggestion(
                    id=_slug_id("sug", sug.category, s_idx),
                    text=sug.text,
                    category=sug.category,
                    quote=sug.quote,
                    value=TBC,
                )
            )
        else:
            dropped_suggestions += 1

    question_candidates.sort(key=lambda t: (-t[0], t[1]))
    ranked_questions = [
        RankedQuestion(rank=rank, topic=topic, question=q_text)
        for rank, (_, _, topic, q_text) in enumerate(question_candidates, start=1)
    ]

    locked_items = sum(1 for x in brief_items + checklist_items if x.locked)
    guardrail = GuardrailReport(
        verified_quotes=verified_quotes,
        locked_items=locked_items,
        downgraded=downgraded,
        dropped_suggestions=dropped_suggestions,
    )

    response = AuditResponse(
        summary=evaluation.summary,
        audit=audit_items,
        questions=ranked_questions,
        suggestions=suggestions,
        brief=brief_items,
        checklist=checklist_items,
        guardrail=guardrail,
    )
    object.__setattr__(response, "report", guardrail)
    return response
import re
from typing import List, Optional
from app.schemas import (
    AuditResult,
    ClarificationQuestion,
    ClientClarificationDraft,
    ConfirmedItem,
    FlaggedItem,
)


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip().lower()


def has_verbatim_quote(quote: Optional[str], source_message: str) -> bool:
    if not quote:
        return False
    cleaned = quote.strip().strip('"').strip("'")
    if len(cleaned) < 2:
        return False
    if cleaned in source_message:
        return True
    return _normalize(cleaned) in _normalize(source_message)


def _sanitize_confirmed_list(items: List[ConfirmedItem], source_message: str, downgraded: List[int]) -> List[ConfirmedItem]:
    result: List[ConfirmedItem] = []
    for item in items:
        ok = has_verbatim_quote(item.quote, source_message)
        if ok:
            result.append(
                ConfirmedItem(
                    label=item.label.strip(),
                    detail=item.detail.strip(),
                    quote=item.quote.strip(),
                    verified=True,
                    needs_review=False,
                )
            )
        else:
            downgraded[0] += 1
            result.append(
                ConfirmedItem(
                    label=item.label.strip(),
                    detail=f"{item.detail.strip()} (Unverified against exact quote — held for review)",
                    quote=(item.quote or "").strip(),
                    verified=False,
                    needs_review=True,
                )
            )
    return result


def enforce_guardrails(raw: AuditResult, source_message: str) -> AuditResult:
    downgraded = [0]

    confirmed_brief = _sanitize_confirmed_list(raw.confirmed_brief, source_message, downgraded)
    deliverables = _sanitize_confirmed_list(raw.deliverables_checklist, source_message, downgraded)
    suggestions = _sanitize_confirmed_list(raw.suggestions, source_message, downgraded)

    flagged: List[FlaggedItem] = []
    for f in raw.unclear_or_missing:
        q = f.quote.strip() if (f.quote and has_verbatim_quote(f.quote, source_message)) else None
        flagged.append(
            FlaggedItem(
                item=f.item.strip(),
                reason=f.reason.strip(),
                quote=q,
                locked_status="To be confirmed",
            )
        )

    for item in confirmed_brief + deliverables:
        if item.needs_review:
            flagged.append(
                FlaggedItem(
                    item=item.label,
                    reason="No exact quote found in client message; requires freelancer/client confirmation.",
                    quote=None,
                    locked_status="To be confirmed",
                )
            )

    deduped_flagged: List[FlaggedItem] = []
    seen_flagged = set()
    for f in flagged:
        key = _normalize(f.item)
        if key and key not in seen_flagged:
            seen_flagged.add(key)
            deduped_flagged.append(f)

    missing_specs = []
    for ms in raw.missing_specs:
        q = ms.quote.strip() if (ms.quote and has_verbatim_quote(ms.quote, source_message)) else None
        missing_specs.append(
            ms.model_copy(
                update={
                    "gap": ms.gap.strip(),
                    "blocking_question": ms.blocking_question.strip(),
                    "quote": q,
                }
            )
        )

    assumption_risks = []
    review_gate_count = 0
    for ar in raw.assumption_risks:
        ok = has_verbatim_quote(ar.quote, source_message)
        if not ok:
            review_gate_count += 1
        assumption_risks.append(
            ar.model_copy(
                update={
                    "assumption": ar.assumption.strip(),
                    "risk_if_assumed": ar.risk_if_assumed.strip(),
                    "quote": ar.quote.strip() if ok and ar.quote else None,
                    "has_verbatim_quote": ok,
                }
            )
        )

    dependency_triggers = []
    for dt in raw.dependency_triggers:
        ok = has_verbatim_quote(dt.quote, source_message)
        dependency_triggers.append(
            dt.model_copy(
                update={
                    "trigger": dt.trigger.strip(),
                    "depends_on": dt.depends_on.strip(),
                    "scope_impact": dt.scope_impact.strip(),
                    "quote": dt.quote.strip() if ok and dt.quote else None,
                }
            )
        )

    questions: List[ClarificationQuestion] = list(raw.clarification_questions)
    if not questions and missing_specs:
        for ms in missing_specs[:5]:
            questions.append(
                ClarificationQuestion(
                    question=ms.blocking_question,
                    priority="must_answer" if ms.category in ("Timeline & Budget", "Tech & Integrations") else "confirm_later",
                    related_to=ms.category,
                )
            )

    must_first = raw.clarification_draft.must_answer_first or [
        q.question for q in questions if q.priority == "must_answer"
    ][:4]
    later_items = raw.clarification_draft.confirm_later or [
        q.question for q in questions if q.priority != "must_answer"
    ][:4]

    ready_msg = raw.clarification_draft.ready_message.strip()
    if not ready_msg:
        lines = ["Hi! Thanks for sharing the project details. Before we lock scope, could you clarify a couple of items?", ""]
        if must_first:
            lines.append("Priority items to confirm first:")
            for idx, item in enumerate(must_first, 1):
                lines.append(f"{idx}. {item}")
            lines.append("")
        if later_items:
            lines.append("Helpful to confirm next:")
            for idx, item in enumerate(later_items, 1):
                lines.append(f"{idx}. {item}")
        ready_msg = "\n".join(lines).strip()

    clarification_draft = ClientClarificationDraft(
        must_answer_first=must_first,
        confirm_later=later_items,
        ready_message=ready_msg,
    )

    verified_quotes = sum(1 for x in (confirmed_brief + deliverables + suggestions) if x.verified)
    review_gate_count += sum(1 for x in (confirmed_brief + deliverables) if x.needs_review)

    return AuditResult(
        short_summary=raw.short_summary.strip(),
        confirmed_brief=confirmed_brief,
        deliverables_checklist=deliverables,
        unclear_or_missing=deduped_flagged,
        clarification_questions=questions,
        suggestions=suggestions,
        scope_matrix=raw.scope_matrix,
        missing_specs=missing_specs,
        assumption_risks=assumption_risks,
        dependency_triggers=dependency_triggers,
        clarification_draft=clarification_draft,
        verified_quote_count=verified_quotes,
        locked_count=len(deduped_flagged),
        downgraded_count=downgraded[0],
        review_gate_count=review_gate_count,
    )

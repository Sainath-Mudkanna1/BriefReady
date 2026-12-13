import re
from typing import List, Optional
from app.schemas import (
    AIEvaluation,
    AssumptionRiskItem,
    AuditFinding,
    AuditResult,
    ClarificationQuestion,
    ClientClarificationDraft,
    DependencyTriggerItem,
    EditableItem,
    GuardrailReport,
    MissingSpecItem,
    ScopeBoundaryMatrix,
    TBC,
)


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def verify_quote(quote: Optional[str], raw_text: str) -> bool:
    if not quote or not raw_text:
        return False
    q = normalize(quote)
    if not q:
        return False
    return q in normalize(raw_text)


def _build_client_artifacts(
    raw_text: str,
    brief: List[EditableItem],
    checklist: List[EditableItem],
    questions: List[ClarificationQuestion],
) -> tuple[ScopeBoundaryMatrix, List[MissingSpecItem], List[AssumptionRiskItem], List[DependencyTriggerItem], ClientClarificationDraft]:
    in_scope = [f"{item.label}: {item.value}" for item in (brief + checklist) if not item.locked]
    needs_sign_off = [f"{item.label} ({item.value})" for item in (brief + checklist) if item.locked]
    out_of_scope = [
        "Any unquoted features, budget tiers, or rush timelines not explicitly confirmed in the client message"
    ]

    missing_specs: List[MissingSpecItem] = []
    assumption_risks: List[AssumptionRiskItem] = []
    dependency_triggers: List[DependencyTriggerItem] = []

    for q in questions:
        cat = "Timeline & Budget" if any(k in q.topic.lower() for k in ("time", "deadline", "launch", "budget", "cost", "price")) else "Tech & Integrations"
        missing_specs.append(
            MissingSpecItem(
                category=cat,
                gap=f"Unconfirmed {q.topic.lower()}",
                blocking_question=q.question,
                quote=None,
            )
        )

    for item in brief + checklist:
        if item.locked:
            has_q = verify_quote(item.quote, raw_text)
            assumption_risks.append(
                AssumptionRiskItem(
                    assumption=f"Assuming scope or value for {item.label}",
                    risk_if_assumed=f"Treating '{item.label}' as settled without confirmation can cause rework or scope creep.",
                    quote=item.quote if has_q else None,
                    has_verbatim_quote=has_q,
                )
            )
            dependency_triggers.append(
                DependencyTriggerItem(
                    trigger=f"Finalizing {item.label}",
                    depends_on=f"Client confirmation on {item.label}",
                    scope_impact="May adjust delivery schedule or revision count once clarified.",
                    quote=item.quote if has_q else None,
                )
            )

    must_first = [q.question for q in questions if q.priority == "must_answer"][:4]
    later_items = [q.question for q in questions if q.priority != "must_answer"][:4]

    lines = ["Hi! Thanks for sharing the details. Before locking scope, could you clarify a few items?", ""]
    if must_first:
        lines.append("Priority items to confirm first:")
        for idx, text in enumerate(must_first, 1):
            lines.append(f"{idx}. {text}")
        lines.append("")
    if later_items:
        lines.append("Helpful to confirm next:")
        for idx, text in enumerate(later_items, 1):
            lines.append(f"{idx}. {text}")

    draft = ClientClarificationDraft(
        must_answer_first=must_first,
        confirm_later=later_items,
        ready_message="\n".join(lines).strip(),
    )
    return ScopeBoundaryMatrix(in_scope=in_scope, out_of_scope=out_of_scope, needs_sign_off=needs_sign_off), missing_specs, assumption_risks, dependency_triggers, draft


def apply_guardrails(raw_text: str, evaluation: AIEvaluation) -> AuditResult:
    audit_list: List[AuditFinding] = []
    brief_list: List[EditableItem] = []
    checklist_list: List[EditableItem] = []
    raw_questions: List[tuple[int, str, str]] = []

    verified_quotes = 0
    downgraded = 0

    for idx, ai_item in enumerate(evaluation.items, start=1):
        verdict = (ai_item.verdict or "").strip().lower()
        quote_ok = verify_quote(ai_item.quote, raw_text)
        clean_quote = normalize(ai_item.quote) if (ai_item.quote and quote_ok) else None

        if verdict == "clear" and quote_ok and clean_quote:
            status = "confirmed"
            verified_quotes += 1
            finding_quote = clean_quote
            finding_verified = True
            editable = EditableItem(
                id=f"{ai_item.category}-{idx}",
                label=ai_item.topic,
                value=clean_quote,
                status="draft",
                locked=False,
                quote=clean_quote,
            )
        elif verdict == "missing":
            status = "missing"
            finding_quote = None
            finding_verified = False
            if ai_item.quote:
                downgraded += 1
            editable = EditableItem(
                id=f"{ai_item.category}-{idx}",
                label=ai_item.topic,
                value=TBC,
                status="to_confirm",
                locked=True,
                quote=None,
            )
            q_text = ai_item.question.strip() if ai_item.question else f"Can you clarify: {ai_item.topic}?"
            raw_questions.append((ai_item.priority, ai_item.topic, q_text))
        else:
            status = "unclear"
            finding_quote = clean_quote
            finding_verified = bool(clean_quote and quote_ok)
            if verdict == "clear" and not quote_ok:
                downgraded += 1
            elif quote_ok and clean_quote:
                downgraded += 1
            editable = EditableItem(
                id=f"{ai_item.category}-{idx}",
                label=ai_item.topic,
                value=TBC,
                status="to_confirm",
                locked=True,
                quote=clean_quote,
            )
            q_text = ai_item.question.strip() if ai_item.question else f"Can you clarify: {ai_item.topic}?"
            raw_questions.append((ai_item.priority, ai_item.topic, q_text))

        audit_list.append(
            AuditFinding(
                topic=ai_item.topic,
                category=ai_item.category,
                status=status,
                quote=finding_quote,
                quote_verified=finding_verified,
                reason=ai_item.reason,
            )
        )

        if ai_item.category == "deliverable":
            checklist_list.append(editable)
        else:
            brief_list.append(editable)

    raw_questions.sort(key=lambda entry: (-entry[0], entry[1]))
    questions = [
        ClarificationQuestion(
            topic=topic,
            question=q_text,
            rank=rank_idx,
            priority="must_answer" if prio >= 3 else "confirm_later",
        )
        for rank_idx, (prio, topic, q_text) in enumerate(raw_questions, start=1)
    ]

    locked_items = sum(1 for x in (brief_list + checklist_list) if x.locked)
    scope_matrix, missing_specs, assumption_risks, dependency_triggers, draft = _build_client_artifacts(
        raw_text, brief_list, checklist_list, questions
    )

    return AuditResult(
        short_summary=evaluation.summary or "",
        audit=audit_list,
        brief=brief_list,
        checklist=checklist_list,
        questions=questions,
        suggestions=[],
        report=GuardrailReport(
            verified_quotes=verified_quotes,
            downgraded=downgraded,
            locked_items=locked_items,
        ),
        scope_matrix=scope_matrix,
        missing_specs=missing_specs,
        assumption_risks=assumption_risks,
        dependency_triggers=dependency_triggers,
        clarification_draft=draft,
    )

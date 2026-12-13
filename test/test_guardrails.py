import pytest
from pydantic import ValidationError

from app.guardrails import apply_guardrails, normalize, verify_quote
from app.schemas import AIEvaluation, AIItem, AISuggestion, AuditRequest, ClientProfileContext, EditableItem, TBC
from app.suggestions import build_suggestions

RAW = "We need a \u201cmodern logo\u201d in  blue.\nLaunch is soon."


def item(topic="Logo style", verdict="clear", quote="modern logo", **kw):
    return AIItem(
        topic=topic,
        category=kw.pop("category", "brief"),
        verdict=verdict,
        quote=quote,
        reason=kw.pop("reason", "r"),
        **kw,
    )


def run(raw, *items):
    return apply_guardrails(raw, AIEvaluation(summary="s", items=list(items)))


def test_exact_quote_confirmed():
    r = run(RAW, item())
    assert r.audit[0].status == "confirmed" and r.audit[0].quote_verified
    assert r.brief[0].value == "modern logo" and not r.brief[0].locked
    assert r.report.verified_quotes == 1


def test_normalization_but_case_sensitive():
    assert verify_quote("in blue. Launch", RAW)
    assert verify_quote("\u201cmodern logo\u201d", RAW)
    assert not verify_quote("Modern Logo", RAW)
    assert normalize("a \n b") == "a b"


def test_fabricated_quote_downgraded_and_locked():
    r = run(RAW, item(quote="a minimalist logo under $500"))
    assert r.audit[0].status == "unclear" and r.audit[0].quote is None
    assert r.brief[0].value == TBC and r.brief[0].locked
    assert r.report.downgraded and r.report.verified_quotes == 0


def test_clear_without_quote_is_downgraded():
    r = run(RAW, item(quote=None))
    assert r.audit[0].status == "unclear" and r.brief[0].value == TBC


@pytest.mark.parametrize("verdict", ["vague", "ambiguous", "inaccurate"])
def test_ai_flagged_unclear_keeps_real_quote_but_locks_value(verdict):
    r = run(RAW, item(topic="Deadline", verdict=verdict, quote="Launch is soon", question="Which date?"))
    assert r.audit[0].status == "unclear" and r.audit[0].quote == "Launch is soon"
    assert r.brief[0].value == TBC and r.brief[0].locked
    assert r.questions[0].question == "Which date?"


def test_ai_missing_drops_quote_and_locks_deliverable():
    r = run(RAW, item(topic="File formats", verdict="missing", quote="blue", category="deliverable"))
    assert r.audit[0].status == "missing" and r.audit[0].quote is None
    assert r.checklist[0].value == TBC and r.checklist[0].locked and not r.brief


def test_questions_ranked_by_priority_with_fallback():
    r = run(
        RAW,
        item("A", "vague", None, priority=2),
        item("B", "missing", None, priority=5, question="Budget?"),
        item("C", "clear"),
    )
    assert [q.topic for q in r.questions] == ["B", "A"]
    assert r.questions[1].question == "Can you clarify: A?" and r.questions[0].rank == 1


def test_empty_input_never_confirms():
    assert not verify_quote("", "") and not verify_quote("x", "")
    r = run("", item())
    assert r.audit[0].status == "unclear" and r.brief[0].locked
    assert apply_guardrails("", AIEvaluation(summary="")).audit == []


def test_mixed_language_quotes():
    raw = "Necesito un folleto bilingüe y 请保持简洁. Tamaño A5."
    assert verify_quote("请保持简洁", raw) and verify_quote("bilingüe", raw)
    assert not verify_quote("请保持专业", raw)
    r = run(raw, item("Tone", quote="请保持简洁"), item("Size", quote="Tamaño A4"))
    assert [a.status for a in r.audit] == ["confirmed", "unclear"]


def test_editable_item_rules():
    with pytest.raises(ValidationError):
        EditableItem(id="1", label="x", value="y", status="confirmed")
    e = EditableItem(id="1", label="x", value="invented", status="to_confirm")
    assert e.value == TBC and e.locked


def test_suggestions_must_be_grounded_and_unique():
    ev = AIEvaluation(
        summary="s",
        suggestions=[
            AISuggestion(text="Confirm logo file formats", category="deliverable", quote="modern logo"),
            AISuggestion(text="Confirm logo file formats", category="deliverable", quote="modern logo"),
            AISuggestion(text="Confirm budget", category="brief", quote="a $500 budget"),
        ],
    )
    out, dropped = build_suggestions(RAW, ev, [])
    assert len(out) == 1 and dropped == 2 and out[0].value == TBC


def test_audit_request_accepts_profile():
    req = AuditRequest(
        text="Need a landing page",
        profile=ClientProfileContext(
            name="Web Studio",
            tech_stack="React",
            standard_timeline="Confirm launch date",
            agency_rules=["Scope sign-off"],
        ),
    )
    assert req.profile is not None and req.profile.name == "Web Studio"
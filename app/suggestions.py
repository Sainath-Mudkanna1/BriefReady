"""Request-specific suggestions. Each must be grounded in a verbatim quote;
all are surfaced as 'To be confirmed', never as scope."""
from .guardrails import normalize, verify_quote
from .schemas import AIEvaluation, Suggestion

MAX_SUGGESTIONS = 6


def build_suggestions(raw: str, ev: AIEvaluation, existing_topics: list[str]) -> tuple[list[Suggestion], int]:
    seen = {normalize(t).lower() for t in existing_topics if t and t.strip()}
    out: list[Suggestion] = []
    dropped = 0

    for s in ev.suggestions:
        text = s.text.strip()
        key = normalize(text).lower()
        if not text or not key or key in seen or not verify_quote(s.quote, raw):
            dropped += 1
            continue
        if len(out) >= MAX_SUGGESTIONS:
            dropped += 1
            continue
        seen.add(key)
        out.append(
            Suggestion(
                id=f"sug-{s.category}-{len(out) + 1}",
                text=text,
                category=s.category,
                quote=s.quote.strip() if s.quote else None,
            )
        )

    return out, dropped
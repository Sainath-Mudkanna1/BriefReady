from typing import List, Tuple
from app.guardrails import normalize, verify_quote
from app.schemas import AIEvaluation, EditableItem, TBC


def build_suggestions(
    raw_text: str,
    evaluation: AIEvaluation,
    existing_labels: List[str],
) -> Tuple[List[EditableItem], int]:
    accepted: List[EditableItem] = []
    seen = {normalize(lbl).lower() for lbl in existing_labels if lbl}
    dropped = 0

    for idx, sug in enumerate(evaluation.suggestions, start=1):
        label = normalize(sug.text)
        key = label.lower()
        if not label or key in seen:
            dropped += 1
            continue
        if not verify_quote(sug.quote, raw_text):
            dropped += 1
            continue
        seen.add(key)
        accepted.append(
            EditableItem(
                id=f"sug-{idx}",
                label=label,
                value=TBC,
                status="to_confirm",
                locked=True,
                quote=normalize(sug.quote),
            )
        )

    return accepted, dropped

import os
from typing import Optional
from google import genai
from google.genai import types
from app.guardrails import apply_guardrails
from app.schemas import AIEvaluation, AuditResult, ClientProfileContext
from app.suggestions import build_suggestions


class GeminiConfigError(RuntimeError):
    """Raised when Gemini API configuration is missing or invalid."""


class GeminiError(RuntimeError):
    """Raised when a Gemini request or response validation fails."""


SYSTEM_INSTRUCTION = """You are BriefReady, an evidence-first scope auditor for freelancers.
Analyze the client's message strictly against what is written. Never invent requirements, timelines, budgets, or deliverables.
For every item in `items` and `suggestions`, include an exact substring `quote` copied from the client message whenever possible, and set `verdict` to `clear`, `vague`, `ambiguous`, `inaccurate`, or `missing`.
"""


def evaluate_request(message: str, profile: Optional[ClientProfileContext] = None) -> AuditResult:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise GeminiConfigError("GEMINI_API_KEY is not configured.")

    model_name = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    try:
        client = genai.Client(api_key=api_key)
        profile_info = ""
        if profile:
            rules = ", ".join(profile.agency_rules) if profile.agency_rules else "None"
            profile_info = (
                f"\nProfile: {profile.name} | Stack: {profile.tech_stack} | "
                f"Timeline: {profile.standard_timeline} | Rules: {rules}\n"
            )
        response = client.models.generate_content(
            model=model_name,
            contents=f"{profile_info}\nClient Message:\n{message}",
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_INSTRUCTION,
                response_mime_type="application/json",
                response_schema=AIEvaluation,
                temperature=0.15,
            ),
        )
    except GeminiConfigError:
        raise
    except Exception as exc:
        raise GeminiError(f"Gemini request failed: {exc}") from exc

    if not response.text:
        raise GeminiError("Empty response from Gemini.")

    try:
        evaluation = AIEvaluation.model_validate_json(response.text)
    except Exception as exc:
        raise GeminiError(f"Invalid structured evaluation from Gemini: {exc}") from exc

    result = apply_guardrails(message, evaluation)
    existing = [x.label for x in (result.brief + result.checklist)]
    suggestions, _ = build_suggestions(message, evaluation, existing)
    result.suggestions = suggestions
    return result

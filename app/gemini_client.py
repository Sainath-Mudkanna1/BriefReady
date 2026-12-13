import os
from typing import Optional
from google import genai
from google.genai import types
from app.guardrails import enforce_guardrails
from app.schemas import AuditResult, ClientProfileContext


class GeminiConfigError(RuntimeError):
    """Raised when Gemini API configuration is missing or invalid."""


class GeminiError(RuntimeError):
    """Raised when a Gemini request or response validation fails."""


SYSTEM_INSTRUCTION = """You are BriefReady, an evidence-first scope auditor for freelancers and client service teams.
Analyze the client message strictly against what is explicitly stated. Never invent requirements, dates, budgets, tools, or deliverables.

Rules:
1. Every item in confirmed_brief, deliverables_checklist, and suggestions MUST include an exact substring `quote` copied verbatim from the client message.
2. Vague adjectives ("modern", "sleek", "clean"), relative urgency ("ASAP", "soon", "quick"), unverified attachments/docs, or missing specs (budget, deadline, stack, assets, access) belong in `unclear_or_missing`, `missing_specs`, and `assumption_risks` — never silently promoted to confirmed scope.
3. `scope_matrix` separates:
   - `in_scope`: explicitly requested deliverables backed by client wording
   - `out_of_scope`: items not requested or explicitly excluded/unconfirmed that should not be assumed included
   - `needs_sign_off`: ambiguous/vague requests or loose notes requiring explicit client approval
4. `missing_specs` categorizes missing details into `Design & Assets`, `Tech & Integrations`, `Timeline & Budget`, or `Access & Approvals` with a crisp `blocking_question`.
5. `assumption_risks` highlights interpretations a typical chatbot might guess (e.g., assuming a template, rush fee, or specific CMS) and sets `has_verbatim_quote` accurately.
6. `dependency_triggers` identifies what external inputs or changes unlock work or trigger a scope/price revision.
7. `clarification_draft` produces a concise, courteous message the freelancer can paste directly to the client.
8. If a profile context is provided, treat it as reference expectations only—never claim the client already requested something from the profile unless quoted in the client message.
"""


def evaluate_request(message: str, profile: Optional[ClientProfileContext] = None) -> AuditResult:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise GeminiConfigError("GEMINI_API_KEY is not configured.")

    model_name = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    try:
        client = genai.Client(api_key=api_key)

        profile_text = ""
        if profile:
            profile_text = (
                f"\nReference Profile: {profile.name}\n"
                f"- Preferred Tech Stack: {profile.tech_stack or 'Not specified'}\n"
                f"- Standard Timeline Rule: {profile.standard_timeline or 'Not specified'}\n"
                f"- Agency / Guardrail Rules: {profile.agency_rules or 'Not specified'}\n"
            )

        prompt = f"{profile_text}\nClient Message:\n\"\"\"\n{message}\n\"\"\""

        response = client.models.generate_content(
            model=model_name,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_INSTRUCTION,
                response_mime_type="application/json",
                response_schema=AuditResult,
                temperature=0.15,
            ),
        )
    except GeminiConfigError:
        raise
    except Exception as exc:
        raise GeminiError(f"Gemini request failed: {exc}") from exc

    if not response.text:
        raise GeminiError("Empty response returned from Gemini.")

    try:
        parsed = AuditResult.model_validate_json(response.text)
    except Exception as exc:
        raise GeminiError(f"Failed to parse Gemini response: {exc}") from exc

    return enforce_guardrails(parsed, message)

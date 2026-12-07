"""BriefReady: stateless. The request text is processed in memory and never stored or logged."""
from pathlib import Path
from fastapi.templating import Jinja2Templates

BASE_DIR = Path(__file__).resolve().parent.parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from .gemini_client import GeminiConfigError, GeminiError, evaluate_request
from .guardrails import apply_guardrails
from .schemas import AuditRequest, AuditResponse
from .suggestions import build_suggestions

app = FastAPI(title="BriefReady")
templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))

PRESETS = [
    {"name": "Vague logo", "text": "Hi! We need a logo for our new coffee brand. Something modern but warm, you know the vibe. We launch soon so ASAP please."},
    {"name": "Website refresh", "text": "Our website is outdated. Please redesign the homepage and the pricing page, keep our blue brand colour, and make it mobile friendly. Budget is flexible. Needs to be done by the end of next month."},
    {"name": "Mixed language", "text": "Necesito un folleto para mi tienda. Debe ser bilingüe (English / español) y 请保持简洁. Tamaño A5, impresión a color."},
]


@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    return templates.TemplateResponse(request, "index.html", {"presets": PRESETS})


@app.post("/api/audit", response_model=AuditResponse)
async def audit(req: AuditRequest, response: Response):
    response.headers["Cache-Control"] = "no-store"
    try:
        ev = await evaluate_request(req.text)
    except GeminiConfigError as e:
        raise HTTPException(503, str(e))
    except GeminiError as e:
        raise HTTPException(502, str(e))

    g = apply_guardrails(req.text, ev)
    suggestions, dropped = build_suggestions(req.text, ev, [a.topic for a in g.audit])
    g.report.dropped_suggestions = dropped
    return AuditResponse(summary=ev.summary.strip(), audit=g.audit, questions=g.questions,
                         suggestions=suggestions, brief=g.brief, checklist=g.checklist,
                         guardrail=g.report)


@app.get("/healthz")
async def healthz():
    return {"status": "ok"}

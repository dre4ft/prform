import importlib.util
import json
import os
import shutil
import tempfile
from uuid import uuid4

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import coaching

# the feature routers file names contain dashes, so they must be loaded via importlib
_ROUTER_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "macrotrack-api.py")
_router_spec = importlib.util.spec_from_file_location("macrotrack_router", _ROUTER_PATH)
macrotrack_router = importlib.util.module_from_spec(_router_spec)
_router_spec.loader.exec_module(macrotrack_router)

_LIFT_ROUTER_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lifttrack-api.py")
_lift_router_spec = importlib.util.spec_from_file_location("lifttrack_router", _LIFT_ROUTER_PATH)
lifttrack_router = importlib.util.module_from_spec(_lift_router_spec)
_lift_router_spec.loader.exec_module(lifttrack_router)

_FIT_ROUTER_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fittrack-api.py")
_fit_router_spec = importlib.util.spec_from_file_location("fittrack_router", _FIT_ROUTER_PATH)
fittrack_router = importlib.util.module_from_spec(_fit_router_spec)
_fit_router_spec.loader.exec_module(fittrack_router)

import agent as agent_mod
import checkin as checkin_mod

# l'agent exécute les tools de check-in via sa propre copie du module : il faut
# réutiliser la MÊME instance pour lire l'état partagé (formulaire en attente)
checkin_tools = agent_mod.ct

_agent = agent_mod.Agent()

# Long-Term Coach : conversation dédiée au check-in, avec le snapshot injecté
# dans son prompt à chaque démarrage (aucun tool de lecture nécessaire)
# system_prompt="" : _default_prompt passe à False, le prompt assigné ensuite
# (onboarding_system_prompt / checkin_system_prompt) est réellement utilisé par run()
_checkin_agent = agent_mod.Agent(tools=agent_mod.mt.TOOLS + agent_mod.lt.TOOLS
                                + agent_mod.ft.TOOLS + checkin_tools.TOOLS,
                                system_prompt="")

##################################
#App
##################################

app = FastAPI(title="PRFORM API")
app.include_router(macrotrack_router.router)
app.include_router(lifttrack_router.router)
app.include_router(fittrack_router.router)

@app.middleware("http")
async def no_cache_static(request, call_next):
    response = await call_next(request)
    # index.html must not be cached either: a stale HTML paired with a fresh
    # app.js breaks the whole SPA (JS looks for elements that don't exist)
    if request.url.path.startswith("/static") or request.url.path == "/":
        response.headers["Cache-Control"] = "no-cache"
    return response

_STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
app.mount("/static", StaticFiles(directory=_STATIC_DIR), name="static")

@app.get("/", include_in_schema=False)
def index(request: Request, code: str = "", error: str = ""):
    # landing du consentement Google Health OAuth : le redirect est sans chemin
    # (http://localhost:<port>/), le code est donc reçu sur la route racine
    if code or error:
        return fittrack_router.oauth_landing(
            code, error, fittrack_router.build_redirect_uri(request))
    return FileResponse(os.path.join(_STATIC_DIR, "index.html"))

@app.post("/agent/chat", include_in_schema=False)
def agent_chat(message:str = Form(...), images:list[UploadFile] = File(default=[])):
    tmpdir = tempfile.mkdtemp(prefix="prform_agent_")
    paths = []
    try:
        for image in images:
            ext = os.path.splitext(image.filename or "")[1].lower() or ".png"
            path = os.path.join(tmpdir, f"{uuid4().hex}{ext}")
            with open(path, "wb") as f:
                f.write(image.file.read())
            paths.append(path)
        result = _agent.run(message, images=paths or None)
        return {
            "answer": result["answer"],
            "tool_calls": result["tool_calls"],
            "iterations": result["iterations"],
        }
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)

def _start_onboarding() -> dict:
    """Mode INITIALIZATION : onboarding stratégique bodybuilding."""
    try:
        context = checkin_mod.start_checkin()
        _checkin_agent.reset()
        _checkin_agent.system_prompt = checkin_mod.onboarding_system_prompt(context)
        result = _checkin_agent.run(
            "Start the coaching initialization: introduce yourself briefly, then "
            "create your first assessment form with the create_checkin_form tool.")
        return {
            "answer": result["answer"],
            "form": checkin_tools.get_pending_form(),
            "tool_calls": result["tool_calls"],
            "context": context,
        }
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))

@app.post("/checkin/init", include_in_schema=False)
def checkin_init():
    """INITIALIZATION : démarre l'onboarding. Si une roadmap active existe,
    demande une confirmation explicite de Full Reset (aucune destruction)."""
    if coaching.has_active_roadmap():
        return {
            "reset_required": True,
            "message": "A coaching roadmap is already active. Starting a new "
                       "initialization requires a full reset — the current cycle "
                       "is archived, history and tracking data are kept.",
        }
    return _start_onboarding()

@app.post("/checkin/reset", include_in_schema=False)
def checkin_reset(confirm:bool = Form(...)):
    """RESET : archive le cycle actif (historique conservé) et relance
    l'onboarding. Nécessite une confirmation explicite."""
    if not confirm:
        raise HTTPException(status_code=400, detail="reset requires explicit confirmation")
    coaching.archive_active_cycle()
    return _start_onboarding()

@app.post("/checkin/start", include_in_schema=False)
def checkin_start():
    """CHECKIN : construit le snapshot N-1 -> aujourd'hui et démarre le
    Long-Term Coach avec ce contexte préchargé."""
    try:
        context = checkin_mod.start_checkin()
        _checkin_agent.reset()
        _checkin_agent.system_prompt = checkin_mod.checkin_system_prompt(context)
        result = _checkin_agent.run(
            "Start the check-in: analyze the period from the injected context and "
            "ask the user your first questions.")
        return {
            "answer": result["answer"],
            "form": checkin_tools.get_pending_form(),
            "tool_calls": result["tool_calls"],
            "context": context,
        }
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))

@app.post("/checkin/chat", include_in_schema=False)
def checkin_chat(message:str = Form(...)):
    try:
        result = _checkin_agent.run(message)
        return {
            "answer": result["answer"],
            "form": checkin_tools.get_pending_form(),
            "tool_calls": result["tool_calls"],
        }
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))

class checkin_form_answer(BaseModel):
    form_id : str
    answers : dict

@app.post("/checkin/form-answer", include_in_schema=False)
def checkin_form_answer(payload:checkin_form_answer):
    """Réponses structurées d'un formulaire, renvoyées à l'agent."""
    try:
        content = json.dumps({"form_id": payload.form_id,
                              "answers": payload.answers}, ensure_ascii=False)
        result = _checkin_agent.run(f"FORM ANSWERS:\n{content}")
        return {
            "answer": result["answer"],
            "form": checkin_tools.get_pending_form(),
            "tool_calls": result["tool_calls"],
        }
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))

@app.get("/checkin/context", include_in_schema=False)
def checkin_context():
    return checkin_mod.active_context() or {}

@app.get("/coaching/roadmap", include_in_schema=False)
def coaching_roadmap():
    return coaching.load_roadmap_view()

class goal_status_update(BaseModel):
    status : str

@app.put("/coaching/goals/{goal_id}/status", include_in_schema=False)
def coaching_goal_status(goal_id:str, payload:goal_status_update):
    if not coaching.set_goal_status(goal_id, payload.status):
        raise HTTPException(status_code=404, detail=f"goal {goal_id} not found")
    return coaching.load_roadmap_view()

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="100.70.118.66", port=8000)

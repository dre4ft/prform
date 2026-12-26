import importlib.util
import os
import shutil
import tempfile
from uuid import uuid4

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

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

_agent = agent_mod.Agent()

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

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="100.70.118.66", port=8000)

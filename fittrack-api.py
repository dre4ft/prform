import importlib.util
import os
from datetime import date

from fastapi import APIRouter, HTTPException, Path, Request
from fastapi.responses import HTMLResponse

# the Google Health connector (ghealth.py) is loaded via importlib
# like the other feature modules
_GH_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ghealth.py")
_gh_spec = importlib.util.spec_from_file_location("ghealth", _GH_PATH)
ghealth = importlib.util.module_from_spec(_gh_spec)
_gh_spec.loader.exec_module(ghealth)


##################################
#Helpers
##################################

_DATE_PATTERN = r"^\d{2}-\d{2}-\d{4}$" # day-month-year on 2 char

def _parse_date(date_str: str) -> date:
    d, m, y = date_str.split("-")
    return date(int(y), int(m), int(d))


##################################
#Routes
##################################

router = APIRouter(prefix="/fittrack", tags=["fittrack"])

# le redirect OAuth est sans chemin (http://localhost:<port>/) : c'est le seul
# format de loopback documenté pour les clients OAuth "installed". L'échange
# du code est géré par la route racine de prform.py via oauth_landing().
def build_redirect_uri(request: Request) -> str:
    port = request.url.port or 8000
    return f"http://localhost:{port}/"

@router.get("/auth/status")
def auth_status():
    """True si un access token valide est disponible (le rafraîchit si
    nécessaire avant expiration)."""
    try:
        ghealth.get_access_token()
        return {"authenticated": True}
    except ghealth.GHealthError as exc:
        return {"authenticated": False, "error": str(exc)}

@router.get("/auth/url")
def auth_url(request: Request):
    """URL de consentement Google Health, avec redirect vers la route racine."""
    return {"auth_url": ghealth.get_auth_url(build_redirect_uri(request))}

def oauth_landing(code: str, error: str, redirect_uri: str) -> HTMLResponse:
    if error:
        return HTMLResponse(_AUTH_PAGE.format(
            title="Authentification annulée", mark="&#10007;",
            body=f"Google a renvoyé une erreur : {error}",
        ), status_code=400)
    try:
        ghealth.exchange_code(code, redirect_uri)
    except ghealth.GHealthError as exc:
        return HTMLResponse(_AUTH_PAGE.format(
            title="Échec de l'authentification", mark="&#10007;",
            body=str(exc),
        ), status_code=400)
    return HTMLResponse(_AUTH_PAGE.format(
        title="Google Health connecté", mark="&#10003;",
        body="Authentification réussie. Vous pouvez fermer cet onglet — la synchronisation reprend automatiquement.",
    ))

_AUTH_PAGE = """<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>PRFORM · {title}</title>
<style>
  body {{ font-family: system-ui, sans-serif; background: #0B0F14; color: #E5E9F0;
         display: flex; align-items: center; justify-content: center; min-height: 100vh; margin: 0; }}
  main {{ max-width: 420px; text-align: center; padding: 24px; }}
  h1 {{ font-size: 1.4rem; }}
  p {{ color: #9AA6B2; line-height: 1.5; }}
  .mark {{ width: 56px; height: 56px; margin: 0 auto 16px; border-radius: 50%;
           background: #A3FF5F; display: flex; align-items: center; justify-content: center;
           font-size: 1.8rem; color: #0B0F14; }}
</style>
</head>
<body>
<main>
  <div class="mark">{mark}</div>
  <h1>{title}</h1>
  <p>{body}</p>
</main>
</body>
</html>"""

@router.get("/{date}")
def read_day(date: str = Path(pattern=_DATE_PATTERN)):
    """Local data of the day (no Google Health call)."""
    data = ghealth.load_day(_parse_date(date))
    if data is None:
        return {"date": _parse_date(date).isoformat(), "synced": False}
    return {"synced": True, **data}

@router.post("/{date}/refresh")
def refresh_day(date: str = Path(pattern=_DATE_PATTERN)):
    """Hard refresh: fetch the day from Google Health and update the local file."""
    try:
        summary = ghealth.refresh_day(_parse_date(date))
    except ghealth.GHealthError as exc:
        raise HTTPException(status_code=502, detail=str(exc))
    return {"synced": True, **summary}

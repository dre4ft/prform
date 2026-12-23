"""Connecteur Google Health API (v4) — https://health.googleapis.com.

Récupère les données de santé (pas, calories, sommeil, fréquence cardiaque,
poids, exercices) via OAuth 2.0 avec le client desktop `installed`
(client_secret*.json à la racine du projet).

Usage :
    python ghealth.py auth          # consentement navigateur + tokens
    python ghealth.py sync          # résumé du jour
    python ghealth.py sync --days 7 # résumé des 7 derniers jours
    python ghealth.py sync --raw    # + premier dataPoint brut par type

NB : les scopes googlehealth.* sont "Restricted" : l'écran de consentement
doit être en mode test avec le compte Google ajouté comme utilisateur test.
"""

import argparse
import json
import os
import webbrowser
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlparse

import httpx

ROOT = Path(__file__).resolve().parent
FIT_FOLDER = ROOT / "fittrack"
BASE = "https://health.googleapis.com/v4/users/me"
TOKEN_PATH = ROOT / ".ghealth_token.json"

SCOPES = [
    "https://www.googleapis.com/auth/googlehealth.activity_and_fitness.readonly",
    "https://www.googleapis.com/auth/googlehealth.health_metrics_and_measurements.readonly",
    "https://www.googleapis.com/auth/googlehealth.sleep.readonly",
    "https://www.googleapis.com/auth/googlehealth.profile.readonly",
]

REDIRECT_URI = "http://localhost"

# type de données -> préfixe des champs de filtre (snake_case)
DATA_TYPES = {
    "steps": "steps",
    "distance": "distance",
    "floors": "floors",
    "exercise": "exercise",
    "total-calories": "total_calories",
    "heart-rate": "heart_rate",
    "weight": "weight",
    "sleep": "sleep",
}


class GHealthError(Exception):
    pass


# ---------------------------------------------------------------------------
# OAuth
# ---------------------------------------------------------------------------

def _load_client_config() -> dict:
    candidates = list(ROOT.glob("client_secret*.json"))
    if not candidates:
        raise GHealthError("Aucun fichier client_secret*.json à la racine du projet.")
    data = json.loads(candidates[0].read_text())
    return data.get("installed") or data.get("web") or data


def get_auth_url(redirect_uri: str = REDIRECT_URI) -> str:
    cfg = _load_client_config()
    params = {
        "client_id": cfg["client_id"],
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": " ".join(SCOPES),
        "access_type": "offline",
    }
    return f"{cfg['auth_uri']}?{urlencode(params)}"


def exchange_code(code: str, redirect_uri: str = REDIRECT_URI) -> dict:
    cfg = _load_client_config()
    resp = httpx.post(
        cfg["token_uri"],
        data={
            "code": code,
            "client_id": cfg["client_id"],
            "client_secret": cfg["client_secret"],
            "redirect_uri": redirect_uri,
            "grant_type": "authorization_code",
        },
        timeout=30,
    )
    if resp.status_code != 200:
        raise GHealthError(f"Échange du code échoué ({resp.status_code}) : {resp.text}")
    tokens = resp.json()
    tokens["expires_at"] = (
        datetime.now(timezone.utc).timestamp() + tokens.get("expires_in", 3600)
    )
    _save_tokens(tokens)
    return tokens


def _save_tokens(tokens: dict) -> None:
    TOKEN_PATH.write_text(json.dumps(tokens, indent=2))
    TOKEN_PATH.chmod(0o600)


def _load_tokens() -> dict | None:
    if not TOKEN_PATH.exists():
        return None
    return json.loads(TOKEN_PATH.read_text())


def _refresh(tokens: dict) -> None:
    cfg = _load_client_config()
    resp = httpx.post(
        cfg["token_uri"],
        data={
            "client_id": cfg["client_id"],
            "client_secret": cfg["client_secret"],
            "refresh_token": tokens["refresh_token"],
            "grant_type": "refresh_token",
        },
        timeout=30,
    )
    if resp.status_code != 200:
        raise GHealthError(
            f"Refresh du token échoué ({resp.status_code}) : {resp.text[:300]} — "
            "relancez l'authentification (`python ghealth.py auth` ou Sync dans l'app)."
        )
    tokens.update(resp.json())
    tokens["expires_at"] = (
        datetime.now(timezone.utc).timestamp() + tokens.get("expires_in", 3600)
    )
    _save_tokens(tokens)


def get_access_token() -> str:
    """Access token valide, rafraîchi avant expiration (marge de 60 s)."""
    tokens = _load_tokens()
    if not tokens:
        raise GHealthError("Non authentifié : lancez `python ghealth.py auth`.")
    if tokens.get("expires_at", 0) <= datetime.now(timezone.utc).timestamp() + 60:
        _refresh(tokens)
    return tokens["access_token"]


# ---------------------------------------------------------------------------
# Appels API
# ---------------------------------------------------------------------------

def _check_response(resp: httpx.Response) -> dict:
    if resp.status_code == 403:
        raise GHealthError(
            "403 Forbidden : vérifiez que l'API Google Health est activée dans le "
            "projet Cloud, que votre compte est utilisateur test de l'écran de "
            "consentement, et qu'aucun ancien scope fitness.* n'a été consenti."
        )
    if resp.status_code != 200:
        raise GHealthError(f"API Google Health ({resp.status_code}) : {resp.text[:500]}")
    return resp.json()


def _api_get(path: str, params: dict | None = None) -> dict:
    resp = httpx.get(
        f"{BASE}{path}",
        params=params,
        headers={"Authorization": f"Bearer {get_access_token()}"},
        timeout=60,
    )
    return _check_response(resp)


def _api_post(path: str, json_body: dict) -> dict:
    resp = httpx.post(
        f"{BASE}{path}",
        json=json_body,
        headers={"Authorization": f"Bearer {get_access_token()}"},
        timeout=60,
    )
    return _check_response(resp)


def _rfc3339(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _filter_condition(data_type: str, start: datetime, end: datetime) -> str:
    """Règles de filtre officielles (doc `list` de l'API) :
    - types interval (steps, distance...) : {type}.interval.start_time (RFC3339)
    - types sample (heart-rate, weight) : {type}.sample_time.physical_time (RFC3339)
    - sessions hors sommeil (exercise) : {type}.interval.civil_start_time (date ISO)
    - sommeil : sleep.interval.end_time (RFC3339)
    """
    snake = DATA_TYPES[data_type]
    if data_type in ("heart-rate", "weight"):
        member, s, e = (
            f"{snake}.sample_time.physical_time",
            _rfc3339(start),
            _rfc3339(end),
        )
    elif data_type == "sleep":
        member, s, e = "sleep.interval.end_time", _rfc3339(start), _rfc3339(end)
    elif data_type == "exercise":
        member = "exercise.interval.civil_start_time"
        s, e = start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d")
    else:
        member, s, e = (
            f"{snake}.interval.start_time",
            _rfc3339(start),
            _rfc3339(end),
        )
    return f'{member} >= "{s}" AND {member} < "{e}"'


def _list_data_points(data_type: str, start: datetime, end: datetime) -> list[dict]:
    cond = _filter_condition(data_type, start, end)
    points: list[dict] = []
    page_token: str | None = None
    while True:
        params: dict = {"filter": cond, "pageSize": 10000}
        if page_token:
            params["pageToken"] = page_token
        resp = _api_get(f"/dataTypes/{data_type}/dataPoints", params)
        points.extend(resp.get("dataPoints", []))
        page_token = resp.get("nextPageToken")
        if not page_token:
            return points


def _reconcile_data_points(data_type: str, start: datetime, end: datetime) -> list[dict] | None:
    """Fusionne les mesures des différentes sources (Fitbit + HealthKit...).

    Renvoie None si `reconcile` n'est pas supporté pour ce type (-> fallback list).
    """
    cond = _filter_condition(data_type, start, end)
    points: list[dict] = []
    page_token: str | None = None
    while True:
        params: dict = {"filter": cond, "pageSize": 10000}
        if page_token:
            params["pageToken"] = page_token
        resp = httpx.get(
            f"{BASE}/dataTypes/{data_type}/dataPoints:reconcile",
            params=params,
            headers={"Authorization": f"Bearer {get_access_token()}"},
            timeout=60,
        )
        if resp.status_code != 200:
            # la première page échoue -> fallback list ; une page suivante
            # échoue -> on garde les points déjà récupérés
            return points if page_token else None
        data = resp.json()
        points.extend(data.get("dataPoints", []))
        page_token = data.get("nextPageToken")
        if not page_token:
            return points


def _points(data_type: str, start: datetime, end: datetime) -> list[dict]:
    """Points reconciliés (dédupliqués multi-sources) avec repli sur `list`."""
    return _reconcile_data_points(data_type, start, end) or _list_data_points(
        data_type, start, end
    )


def _dig(d, *keys, default=None):
    for key in keys:
        if not isinstance(d, dict) or key not in d:
            return default
        d = d[key]
    return d


def _parse_time(value):
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value / 1000, tz=timezone.utc)
    if isinstance(value, str):
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    return None


def _num(value, default=None):
    """L'API renvoie parfois les nombres en chaînes : on coerce."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


# ---------------------------------------------------------------------------
# Lecteurs typés
# ---------------------------------------------------------------------------

def fetch_steps(start: datetime, end: datetime) -> list[tuple[datetime, int]]:
    out = []
    for dp in _list_data_points("steps", start, end):
        count = _num(_dig(dp, "steps", "count"))
        if count is None:
            count = _num(_dig(dp, "steps", "countSum"))
        if count is None:
            continue
        out.append((_parse_time(_dig(dp, "steps", "interval", "startTime")), int(count)))
    return out


def fetch_heart_rate(start: datetime, end: datetime) -> list[tuple[datetime, float]]:
    out = []
    for dp in _points("heart-rate", start, end):
        bpm = _num(_dig(dp, "heartRate", "beatsPerMinute"))
        if bpm is None:
            continue
        out.append(
            (_parse_time(_dig(dp, "heartRate", "sampleTime", "physicalTime")), bpm)
        )
    return out


def fetch_sleep(start: datetime, end: datetime) -> list[dict]:
    out = []
    for dp in _points("sleep", start, end):
        sleep = dp.get("sleep", {})
        out.append(
            {
                "start": _parse_time(_dig(sleep, "interval", "startTime")),
                "end": _parse_time(_dig(sleep, "interval", "endTime")),
                "minutes_asleep": _num(_dig(sleep, "summary", "minutesAsleep")) or 0,
                "minutes_in_bed": _num(_dig(sleep, "summary", "minutesInSleepPeriod")) or 0,
                "stages": [
                    {"type": st.get("type"), "minutes": _num(st.get("minutes")) or 0}
                    for st in sleep.get("stages", [])
                ],
            }
        )
    return out


def fetch_weight(start: datetime, end: datetime) -> list[tuple[datetime, float]]:
    out = []
    for dp in _points("weight", start, end):
        grams = _num(_dig(dp, "weight", "weightGrams"))
        if grams is None:
            continue
        out.append(
            (_parse_time(_dig(dp, "weight", "sampleTime", "physicalTime")), grams / 1000)
        )
    return out


def fetch_exercise(start: datetime, end: datetime) -> list[dict]:
    out = []
    for dp in _points("exercise", start, end):
        ex = dp.get("exercise", {})
        out.append(
            {
                "name": ex.get("displayName") or ex.get("exerciseType") or "Exercice",
                "type": ex.get("exerciseType"),
                "start": _parse_time(_dig(ex, "interval", "startTime")),
                "end": _parse_time(_dig(ex, "interval", "endTime")),
                "calories_kcal": _num(_dig(ex, "metricsSummary", "caloriesKcal")),
                "steps": _num(_dig(ex, "metricsSummary", "steps")),
                "avg_hr": _num(_dig(ex, "metricsSummary", "averageHeartRateBeatsPerMinute")),
                "source": _dig(dp, "dataSource", "device", "displayName"),
            }
        )
    return out


def _daily_rollup(data_type: str, day: date) -> list[dict]:
    """POST dataPoints:dailyRollUp — pour les types sans `list` (calories, étages...)."""
    next_day = day + timedelta(days=1)
    body = {
        "range": {
            "start": {"date": {"year": day.year, "month": day.month, "day": day.day}},
            "end": {"date": {"year": next_day.year, "month": next_day.month, "day": next_day.day}},
        },
        "windowSizeDays": 1,
    }
    return _api_post(f"/dataTypes/{data_type}/dataPoints:dailyRollUp", body).get(
        "rollupDataPoints", []
    )


def fetch_steps_day(day: date) -> int:
    """Pas du jour via rollup — dédoublonne les sources (Fitbit + HealthKit)."""
    points = _daily_rollup("steps", day)
    return int(sum(_num(_dig(p, "steps", "countSum")) or 0 for p in points))


def fetch_total_calories(day: date) -> float:
    return round(
        sum(_num(_dig(p, "totalCalories", "kcalSum")) or 0 for p in _daily_rollup("total-calories", day)),
        1,
    )


def fetch_floors(day: date) -> int:
    return int(sum(_num(_dig(p, "floors", "countSum")) or 0 for p in _daily_rollup("floors", day)))


def fetch_day_summary(day: date) -> dict:
    """Résumé d'une journée — chaque type échoue indépendamment."""
    start = datetime.combine(day, time.min, tzinfo=timezone.utc)
    end = start + timedelta(days=1)
    summary: dict = {"date": day.isoformat()}

    try:
        # rollup et non somme brute : évite le double comptage multi-sources
        summary["steps"] = fetch_steps_day(day)
    except GHealthError as exc:
        summary["steps_error"] = str(exc)

    try:
        hr = [bpm for _, bpm in fetch_heart_rate(start, end)]
        if hr:
            summary["heart_rate"] = {
                "avg": round(sum(hr) / len(hr), 1),
                "min": min(hr),
                "max": max(hr),
            }
    except GHealthError as exc:
        summary["heart_rate_error"] = str(exc)

    try:
        sleeps = fetch_sleep(start, end)
        summary["sleep_minutes_asleep"] = sum(s["minutes_asleep"] for s in sleeps)
    except GHealthError as exc:
        summary["sleep_error"] = str(exc)

    try:
        weights = fetch_weight(start - timedelta(days=30), end)
        if weights:
            latest = max(weights, key=lambda w: w[0] or datetime.min.replace(tzinfo=timezone.utc))
            summary["weight_kg"] = latest[1]
    except GHealthError as exc:
        summary["weight_error"] = str(exc)

    try:
        exercises = fetch_exercise(start, end)
        summary["exercises"] = [
            {"name": e["name"], "start": e["start"], "end": e["end"]} for e in exercises
        ]
    except GHealthError as exc:
        summary["exercises_error"] = str(exc)

    try:
        summary["total_calories_kcal"] = fetch_total_calories(day)
    except GHealthError as exc:
        summary["calories_error"] = str(exc)

    try:
        summary["floors"] = fetch_floors(day)
    except GHealthError as exc:
        summary["floors_error"] = str(exc)

    return summary


# ---------------------------------------------------------------------------
# Stockage local (fittrack/DD-MM-YYYY.json, comme lifttrack et macrotrack)
# ---------------------------------------------------------------------------

def _day_file(day: date) -> Path:
    return FIT_FOLDER / f"{day.strftime('%d-%m-%Y')}.json"


def save_day(summary: dict) -> None:
    """Écrit le résumé du jour dans fittrack/DD-MM-YYYY.json."""
    path = _day_file(date.fromisoformat(summary["date"]))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(summary, ensure_ascii=False, indent=4, default=str),
        encoding="utf-8",
    )


def load_day(day: date) -> dict | None:
    """Lit le résumé local du jour, ou None s'il n'a jamais été synchronisé."""
    path = _day_file(day)
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def list_tracked_days() -> list[str]:
    if not FIT_FOLDER.is_dir():
        return []
    days = [f[:-5] for f in os.listdir(FIT_FOLDER) if f.endswith(".json")]
    return sorted(days, key=lambda d: datetime.strptime(d, "%d-%m-%Y"))


def refresh_day(day: date) -> dict:
    """Récupère les données Google Health du jour et met à jour le fichier local."""
    summary = fetch_day_summary(day)
    save_day(summary)
    return summary


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description="Connecteur Google Health API v4")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("auth", help="Consentement OAuth et sauvegarde des tokens")
    sync_parser = sub.add_parser("sync", help="Résumé des données de santé")
    sync_parser.add_argument("--days", type=int, default=1)
    sync_parser.add_argument("--raw", action="store_true",
                             help="Affiche un dataPoint brut par type (pour ajuster le parsing)")
    args = parser.parse_args(argv)

    if args.cmd == "auth":
        url = get_auth_url()
        print("Ouvre ce lien dans le navigateur :\n", url)
        webbrowser.open(url)
        redirected = input("Colle l'URL de redirection (http://localhost/?code=...) : ").strip()
        code = parse_qs(urlparse(redirected).query).get("code", [None])[0]
        if not code:
            raise SystemExit("Code d'autorisation introuvable dans l'URL collée.")
        exchange_code(code)
        print(f"Tokens enregistrés dans {TOKEN_PATH}")

    elif args.cmd == "sync":
        today = date.today()
        for offset in range(args.days - 1, -1, -1):
            day = today - timedelta(days=offset)
            summary = fetch_day_summary(day)
            print(json.dumps(summary, ensure_ascii=False, default=str))
            save_day(summary)
        print(f"\n{args.days} jour(s) stocké(s) en local (dossier fittrack/).")
        if args.raw:
            start = datetime.combine(today, time.min, tzinfo=timezone.utc)
            end = start + timedelta(days=1)
            for data_type in DATA_TYPES:
                try:
                    if data_type in ("total-calories", "floors"):
                        points = _daily_rollup(data_type, today)
                        label = f"{len(points)} fenêtres rollup"
                    else:
                        points = _list_data_points(data_type, start, end)
                        label = f"{len(points)} points"
                    print(f"\n--- {data_type} ({label}), premier brut :")
                    print(json.dumps(points[0], ensure_ascii=False, indent=2)[:1500] if points else "(aucun)")
                except GHealthError as exc:
                    print(f"\n--- {data_type} : {exc}")


if __name__ == "__main__":
    main()

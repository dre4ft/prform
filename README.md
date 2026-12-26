# PRFORM

Personal fitness platform with three trackers and an AI coach:

- **MacroTrack** — nutrition: foods database, meals, daily logging, macro goals
- **LiftTrack** — strength training: facilities, exercises, daily workouts, PRs
- **FitTrack** — activity: steps, calories, heart rate, sleep, weight and exercises from Google Health (bracelet data)
- **PRFORM Coach** — AI chat assistant that can read and update your nutrition, workout and activity data via tools

Single-process app: FastAPI backend + vanilla JS SPA (`static/`), with all data stored in local JSON files. No database required.

## Stack

- Python 3, FastAPI, Uvicorn
- Plain HTML/CSS/JS frontend (no build step)
- JSON files for persistence
- Optional AI: LM Studio (local) or DeepSeek (API)
- Open Food Facts for food search and barcode lookup

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # then edit (see below)
```

### AI configuration (`.env`)

The Coach chat requires an AI backend. Choose one:

| Variable | Purpose |
| --- | --- |
| `PRFORM_AI_PROVIDER` | `lmstudio` (local) or `deepseek` (external) |
| `LMSTUDIO_BASE_URL` | LM Studio server URL, e.g. `http://localhost:1234/v1` |
| `LMSTUDIO_MODEL` | Model name served by LM Studio |
| `DEEPSEEK_API_KEY` | DeepSeek API key |
| `DEEPSEEK_MODEL` | DeepSeek model name |

With `lmstudio`, start LM Studio and load a model before launching the app.

## Run

```bash
python prform.py
```

Serves the app on `http://<host>:8000` (host configured at the bottom of `prform.py`).
Interactive API docs (Swagger UI) are available at `/docs`.

## Project layout

```
prform.py                      # app entry point (FastAPI, static serving, agent endpoint)
agent.py                       # Coach agent (tool-calling loop, system prompt)
ai_service.py                  # AI provider abstraction (LM Studio / DeepSeek)
checkin.py                     # Check-in Context Builder (snapshot N-1 → aujourd'hui), journal, roadmap
checkin-tools.py               # Long-Term Coach action tools (update_roadmap, save_checkin)
macrotrack-api.py              # MacroTrack routes
macrotrack-business_service.py # MacroTrack logic (foods, meals, days, goals, Open Food Facts)
macrotrack-tools.py            # Coach tools for nutrition
lifttrack-api.py               # LiftTrack routes
lifttrack-business_service.py  # LiftTrack logic (facilities, exercises, workouts, PRs)
lifttrack-tools.py             # Coach tools for training
fittrack-api.py                # FitTrack routes (local read + Google Health hard refresh)
fittrack-tools.py              # Coach tools for activity data
ghealth.py                     # Google Health API v4 connector (OAuth, fetching, local storage)
static/                        # frontend (index.html, app.js, styles.css)
macrotrack/                    # nutrition data (foods.json, meals.json, daily_tracking/, goals.json)
lifttrack/                     # training data (facilities.json, exercises.json, workouts/)
fittrack/                      # activity data (one JSON file per day, synced from Google Health)
```

## Data storage

| Data | Location |
| --- | --- |
| Foods | `macrotrack/foods.json` |
| Meals | `macrotrack/meals.json` |
| Daily food logs | `macrotrack/daily_tracking/DD-MM-YYYY.json` |
| Macro goals | `macrotrack/goals.json` |
| Food draft | `macrotrack/draft.json` |
| Offline OFF database | `macrotrack/off_products.db` (built from the Open Food Facts CSV export, e.g. `en.openfoodfacts.org.products.csv` at the project root) |
| Facilities | `lifttrack/facilities.json` |
| Exercises | `lifttrack/exercises.json` |
| Workout sets | `lifttrack/workouts/DD-MM-YYYY.json` |
| Fit day summaries | `fittrack/DD-MM-YYYY.json` |

Dates use the `DD-MM-YYYY` format everywhere (API and files).

## API overview

**MacroTrack** — `/foods` (CRUD), `/foods/barcode` (add by barcode number), `/foods/barcode/image` (add from barcode photo), `/foods/search-products` (Open Food Facts text search, offline fallback), `/meals` (CRUD), `/days/{date}` (entries, quick-add, add meal, summary), `/goals` (get/update macro targets), `/describe` (AI nutrition estimation), `/draft` (draft foods: CRUD, summary, commit to a day)

**LiftTrack** — `/facilities` and `/exercises` (CRUD), `/workouts/{date}` (sets, summary), `/prs` (personal records)

**FitTrack** — `GET /fittrack/{date}` reads the local day summary, `POST /fittrack/{date}/refresh` performs a hard refresh from Google Health (the only path that calls the Google API)

**Google Health setup** — requires a `client_secret*.json` at the project root and a test-user Google account (the `googlehealth.*` scopes are restricted). Authentication is handled automatically: when Sync is pressed without valid tokens, the app opens the Google consent page in a new tab, exchanges the code on the root route and resumes the sync. Access tokens are refreshed before expiry (60 s margin) on every hard refresh. CLI fallback: `python ghealth.py auth`, then `python ghealth.py sync [--days N]`.

**Coach** — `POST /agent/chat` with a message and optional images

**Check-in (Long-Term Coach)** — `POST /checkin/start` builds the full data snapshot (previous check-in, roadmap, nutrition, training, health from N-1 to today) and injects it directly into the coach's prompt, so no read tool is needed for the initial analysis. `POST /checkin/chat` continues the check-in conversation; `GET /checkin/context` exposes the active snapshot. The coach saves the check-in to `checkin/journal.json` (snapshot included for traceability) and updates the roadmap in `goals.json`.

## Frontend

The SPA (`static/`) has three main views (MacroTrack, LiftTrack, FitTrack) with sub-tabs, plus the Coach chat. In MacroTrack → Foods, a food can be added three ways: manually, via Open Food Facts text search, or via barcode (number or photo). FitTrack only calls Google Health on explicit user Sync (hard refresh); day browsing reads the local cache.

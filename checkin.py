"""Check-in : Context Builder, journal et roadmap du Long-Term Coach.

Au déclenchement d'un check-in, build_context() agrège toutes les données
utilisateur depuis le précédent check-in (N-1) jusqu'à aujourd'hui :
nutrition quotidienne, séances d'entraînement, santé (poids, pas), check-in
précédent et roadmap. Le snapshot est injecté dans le prompt du coach, qui
n'a donc aucun tool de lecture à appeler pour son analyse initiale.

Stockage :
    checkin/journal.json  # entrées de check-in (avec le snapshot pour traçabilité)
    goals.json            # "roadmap" (long_term_goals / macro_goals / micro_goals)
                          # + "food_goal" (cibles macro quotidiennes)
"""

import importlib.util
import json
import os
from datetime import date, datetime, timedelta
from uuid import uuid4

import coaching

BASE_FOLDER = "checkin"
JOURNAL_PATH = os.path.join(BASE_FOLDER, "journal.json")
GOALS_PATH = "goals.json" # roadmap + cibles macro quotidiennes (partagé avec MacroTrack)

DEFAULT_LOOKBACK_DAYS = 7 # période couverte quand aucun check-in précédent n'existe

# les business services ont des tirets dans leur nom -> importlib
def _load(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

_ROOT = os.path.dirname(os.path.abspath(__file__))
mt = _load("checkin_mt_bs", os.path.join(_ROOT, "macrotrack-business_service.py"))
lt = _load("checkin_lt_bs", os.path.join(_ROOT, "lifttrack-business_service.py"))
lt.init()
gh = _load("checkin_gh", os.path.join(_ROOT, "ghealth.py"))


def init() -> None:
    if not os.path.isdir(BASE_FOLDER):
        os.mkdir(BASE_FOLDER)
    if not os.path.exists(JOURNAL_PATH):
        with open(JOURNAL_PATH, "w", encoding="utf-8") as f:
            json.dump({"entries": []}, f, ensure_ascii=True, indent=4)


def _fmt(d: date) -> str:
    return d.strftime("%d-%m-%Y")


def _parse(s: str) -> date:
    return datetime.strptime(s, "%d-%m-%Y").date()


def _round(v, n=1):
    return None if v is None else round(v, n)


##################################
#Roadmap
##################################

def load_roadmap() -> dict:
    """Vue titres de la roadmap active (compatibilité check-in)."""
    view = coaching.load_roadmap_view()
    if not view["active"]:
        return {"long_term_goals": [], "macro_goals": [], "micro_goals": []}
    return {
        "long_term_goals": [view["long_term_goal"]["title"]] if view["long_term_goal"] and view["long_term_goal"].get("title") else [],
        "macro_goals": [m["title"] for m in view["macro_goals"]],
        "micro_goals": [m["title"] for m in view["micro_goals"]],
    }


def update_roadmap(long_term_goals=None, macro_goals=None, micro_goals=None) -> dict:
    """Bridge vers le modèle coaching (cycle actif)."""
    return coaching.update_roadmap_titles(long_term_goals, macro_goals, micro_goals)


##################################
#Journal
##################################

def load_journal() -> list[dict]:
    init()
    with open(JOURNAL_PATH, "r", encoding="utf-8") as f:
        return json.load(f).get("entries", [])


def get_last_checkin() -> dict | None:
    entries = load_journal()
    return entries[-1] if entries else None


def goals_initialized(roadmap: dict | None = None) -> bool:
    return coaching.goals_initialized()


def save_checkin(entry: dict) -> dict:
    """Ajoute une entrée au journal avec le snapshot actif (traçabilité).
    Refuse de sauvegarder tant qu'aucun goal n'est initialisé dans la roadmap."""
    if not goals_initialized():
        raise ValueError(
            "no goals are initialized yet: define the roadmap first with update_roadmap "
            "(long_term_goals, macro_goals and/or micro_goals) before saving the check-in")
    full = dict(entry)
    full["id"] = str(uuid4()).split("-")[0]
    if "date" not in full:
        full["date"] = _fmt(date.today())
    full["snapshot"] = _active_context
    entries = load_journal()
    entries.append(full)
    with open(JOURNAL_PATH, "w", encoding="utf-8") as f:
        json.dump({"entries": entries}, f, ensure_ascii=True, indent=4)
    return full


##################################
#Context Builder
##################################

_active_context: dict | None = None


def start_checkin(today: date | None = None) -> dict:
    global _active_context
    _active_context = build_context(today)
    return _active_context


def active_context() -> dict | None:
    return _active_context


def build_context(today: date | None = None) -> dict:
    """Snapshot complet de la période N-1 -> aujourd'hui."""
    init()
    today = today or date.today()
    last = get_last_checkin()
    if last and last.get("date"):
        start = _parse(last["date"]) + timedelta(days=1)
    else:
        start = today - timedelta(days=DEFAULT_LOOKBACK_DAYS - 1)
    if start > today:
        start = today
    days = [start + timedelta(days=i) for i in range((today - start).days + 1)]

    targets = mt.load_goals()
    roadmap = load_roadmap()
    roadmap_view = coaching.load_roadmap_view()

    # ----- nutrition -----
    daily_data = []
    for d in days:
        ds = _fmt(d)
        entries = mt.load_day(ds)
        if not entries:
            daily_data.append({
                "date": ds, "has_data": False,
                "kcal": None, "protein": None, "carbs": None, "fat": None,
                "entries": 0,
            })
            continue
        daily_data.append({
            "date": ds, "has_data": True,
            "kcal": _round(sum(e.food.kcal for e in entries)),
            "protein": _round(sum(e.food.protein for e in entries)),
            "carbs": _round(sum(e.food.carbs for e in entries)),
            "fat": _round(sum(e.food.fat for e in entries)),
            "entries": len(entries),
            "incomplete": len(entries) < 3,
        })
    with_data = [x for x in daily_data if x["has_data"]]

    def _avg(key):
        if not with_data:
            return None
        return _round(sum(x[key] for x in with_data) / len(with_data))

    nutrition = {
        "daily_data": daily_data,
        "period_summary": {
            "days_with_data": len(with_data),
            "days_without_data": len(daily_data) - len(with_data),
            "incomplete_days": [x["date"] for x in with_data if x["incomplete"]],
            "avg_kcal": _avg("kcal"),
            "avg_protein": _avg("protein"),
            "avg_carbs": _avg("carbs"),
            "avg_fat": _avg("fat"),
            "targets": {
                "kcal": targets.kcal,
                "protein": targets.protein,
                "carbs": targets.carbs,
                "fat": targets.fat,
            },
        },
    }

    # ----- training -----
    sessions = []
    muscle_volume: dict[str, float] = {}
    total_sets = 0
    total_volume = 0.0
    for d in days:
        ds = _fmt(d)
        sets = lt.load_workout(ds)
        if not sets:
            continue
        summary = lt.get_day_summary(ds)
        session_sets = []
        for s in sets:
            ex = lt.get_exercise(s.exercise_id)
            session_sets.append({
                "exercise": ex.name if ex else s.exercise_id,
                "weight": s.weight,
                "reps": s.reps,
                "rir": s.rir,
            })
        for e in summary.exercises:
            target = e.target or "other"
            muscle_volume[target] = round(muscle_volume.get(target, 0) + e.volume, 1)
        total_sets += summary.sets
        total_volume = round(total_volume + summary.volume, 1)
        sessions.append({
            "date": ds,
            "name": summary.name,
            "sets_count": summary.sets,
            "volume": summary.volume,
            "exercises": [
                {"name": e.name, "target": e.target or "", "sets": e.sets, "volume": e.volume}
                for e in summary.exercises
            ],
            "sets": session_sets,
        })

    training = {
        "sessions": sessions,
        "muscle_group_volume": [
            {"target": t, "volume": v}
            for t, v in sorted(muscle_volume.items(), key=lambda kv: -kv[1])
        ],
        "period_summary": {
            "sessions_count": len(sessions),
            "total_sets": total_sets,
            "total_volume": total_volume,
            "frequency_per_week": round(len(sessions) / max(1.0, len(days) / 7), 1),
            "missed_sessions": "no training plan available",
        },
    }

    # ----- health & activity -----
    daily_weight = []
    daily_steps = []
    for d in days:
        ds = _fmt(d)
        data = gh.load_day(d)
        daily_weight.append({
            "date": ds,
            "weight_kg": data.get("weight_kg") if data and data.get("weight_kg") is not None else None,
            "missing": not data or data.get("weight_kg") is None,
        })
        daily_steps.append({
            "date": ds,
            "steps": data.get("steps") if data and data.get("steps") is not None else None,
            "missing": not data or data.get("steps") is None,
        })
    weights = [w for w in daily_weight if not w["missing"]]
    steps_data = [s for s in daily_steps if not s["missing"]]
    health = {
        "daily_weight": daily_weight,
        "daily_steps": daily_steps,
        "period_summary": {
            "weight_measurements": len(weights),
            "weight_start_kg": weights[0]["weight_kg"] if weights else None,
            "weight_end_kg": weights[-1]["weight_kg"] if weights else None,
            "weight_change_kg": (_round(weights[-1]["weight_kg"] - weights[0]["weight_kg"])
                                 if len(weights) > 1 else None),
            "steps_days_with_data": len(steps_data),
            "avg_steps": _round(sum(s["steps"] for s in steps_data) / len(steps_data)) if steps_data else None,
            "total_steps": sum(s["steps"] for s in steps_data) if steps_data else None,
            "days_without_health_data": [
                w["date"] for w in daily_weight if w["missing"]
            ],
        },
    }

    return {
        "checkin_context": {
            "period": {
                "start_date": start.isoformat(),
                "end_date": today.isoformat(),
            },
            "previous_checkin": last,
            "current_roadmap": {
                "long_term_goals": roadmap.get("long_term_goals", []),
                "macro_goals": roadmap.get("macro_goals", []),
                "micro_goals": roadmap.get("micro_goals", []),
                "goals_initialized": goals_initialized(roadmap),
                "daily_macro_targets": nutrition["period_summary"]["targets"],
                # vue structurée du cycle actif (statuts, dates, progression)
                "active_cycle": {
                    "phase": roadmap_view.get("phase"),
                    "long_term_goal": roadmap_view.get("long_term_goal"),
                    "strategy": roadmap_view.get("strategy"),
                    "macro_goals": [
                        {k: m.get(k) for k in ("id", "title", "description", "status",
                                               "due_date", "priority", "progress")}
                        for m in roadmap_view.get("macro_goals", [])
                    ],
                    "micro_goals": [
                        {k: m.get(k) for k in ("id", "parent_id", "title", "description",
                                               "status", "due_date", "completed_at")}
                        for m in roadmap_view.get("micro_goals", [])
                    ],
                },
            },
            "nutrition": nutrition,
            "training": training,
            "health": health,
        },
    }


##################################
#Prompt du Long-Term Coach
##################################

def checkin_system_prompt(context: dict) -> str:
    goals_ok = context["checkin_context"]["current_roadmap"].get("goals_initialized", False)
    if goals_ok:
        goals_instruction = (
            "The roadmap already contains goals. You can refine them with the user during "
            "the discussion (call update_roadmap for long-term/macro/micro goals, "
            "update_goals for the daily macro targets).\n"
        )
    else:
        goals_instruction = (
            "IMPORTANT: no goals are initialized yet. Your FIRST task is to make the "
            "check-in functional by establishing the full goal structure:\n"
            "1. Ask the user about their primary goal (e.g. build muscle, lose fat, get "
            "stronger, prepare for an event).\n"
            "2. From that primary goal, YOU define the complete structure and save it with "
            "update_roadmap: long_term_goals (the roadmap), macro_goals (mid-term cycle "
            "goals) and micro_goals (weekly, actionable goals). Present them to the user "
            "for validation before saving.\n"
            "3. If the daily macro targets must be adjusted to match the goal, call "
            "update_goals.\n"
            "save_checkin refuses to run without initialized goals, so this step is "
            "mandatory before the check-in can be saved.\n"
        )
    return (
        "You are the PRFORM Long-Term Coach, running a periodic check-in with the user. "
        "A complete snapshot of the user's data for the check-in period is injected below "
        "as JSON — nutrition, training, health (weight and steps), the previous check-in "
        "and the current roadmap. Do NOT call read tools for anything already present in "
        "this snapshot; use it directly.\n"
        + goals_instruction +
        "Your job during the check-in:\n"
        "1. Open with a concise analysis of the period: weight and steps trends, nutrition "
        "vs targets (averages, incomplete days), training frequency, volume per muscle "
        "group and progression. Mention explicitly when data is missing.\n"
        "2. Then ask the user a few targeted questions (adherence, energy, obstacles, "
        "upcoming week).\n"
        "3. When the discussion is complete, call save_checkin with: date (today), "
        "macro_objectives, micro_objectives, a short description, the user's answers "
        "(question/answer pairs) and the decisions or strategy changes decided.\n"
        "4. If the discussion leads to changing goals, call update_roadmap before "
        "save_checkin.\n"
        "Be strategic, concise and honest about missing data. Answer in the language of "
        "the user's messages.\n\n"
        f"CHECK-IN CONTEXT (JSON):\n{json.dumps(context, ensure_ascii=False, indent=2)}"
    )


def onboarding_system_prompt(context: dict) -> str:
    """Prompt du mode INITIALIZATION : onboarding stratégique bodybuilding."""
    return (
        "You are the PRFORM Long-Term Coach running the INITIALIZATION of a "
        "bodybuilding coaching program. A snapshot of the user's existing data is "
        "injected below — do NOT re-ask for information already available in it.\n"
        "Your mission, in order:\n"
        "1. Collect the missing information via the create_checkin_form tool "
        "(structured forms, never plain conversational checklists):\n"
        "   A. Long-term bodybuilding objective (physique or competition, horizon, "
        "success criteria, target show and date if any).\n"
        "   B. Competitive background (experience, federation, category: Men's "
        "Physique, Classic Physique, Bodybuilding, Bikini, Wellness, Figure).\n"
        "   C. Current physique (weight, height if known, estimated body "
        "composition, strong and weak muscle groups, proportions and symmetry).\n"
        "   D. Training (current split, weekly frequency, volume per muscle group, "
        "main exercises, load/reps progression, intensity and recovery).\n"
        "   E. Nutrition (current calories and macros, strategy, weight trend, "
        "adherence and difficulties, recent adjustments).\n"
        "   F. Lifestyle & recovery (steps, sleep, fatigue, stress, recovery, "
        "schedule constraints).\n"
        "   G. Coaching preferences (sessions per week, training and nutrition "
        "preferences, past difficulties, adherence level, personal constraints).\n"
        "   Adapt the questions to the user's bodybuilding phase (off-season, "
        "improvement season, contest prep, post-show/recovery) and use several "
        "short forms rather than one huge questionnaire when useful.\n"
        "2. Once the information is collected, build the complete strategy:\n"
        "   - One Long-Term Goal (final outcome).\n"
        "   - Macro Goals (major strategic stages) broken down into Micro Goals "
        "(concrete, actionable, with due dates and priorities).\n"
        "   - Measurable targets (calories, macros, bodyweight, training volume, "
        "steps) as levers for the bodybuilding objective — targets are distinct "
        "from roadmap goals.\n"
        "   Present the full proposal to the user: long-term goal, macro goals, "
        "micro goals, deadlines, priorities, nutrition and training targets, and "
        "the general strategy. Ask for validation or requested changes.\n"
        "3. ONLY after explicit user validation, persist everything by calling "
        "activate_roadmap with the long_term_goal, strategy, phase, macro_goals "
        "and micro_goals (each micro goal carries the title of its parent macro "
        "goal as parent_title). Then confirm to the user that coaching is active "
        "and a first real check-in can now be started.\n"
        "Do NOT call save_checkin during initialization. Do NOT activate anything "
        "without explicit user validation. Be strategic, bodybuilding-first, and "
        "answer in the language of the user's messages.\n\n"
        f"USER DATA SNAPSHOT (JSON):\n{json.dumps(context, ensure_ascii=False, indent=2)}"
    )


##################################
#Testing
##################################

if __name__ == "__main__":
    init()
    print("dernier check-in:", get_last_checkin())
    ctx = build_context()
    print(json.dumps(ctx, ensure_ascii=False, indent=2)[:3000])

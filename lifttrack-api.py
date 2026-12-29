import importlib.util
import os
import re
from pydantic import BaseModel
from fastapi import APIRouter, HTTPException, Path, Query

import ai_service as ai
import coaching

# the business service file name contains a dash, so it must be loaded via importlib
_BS_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lifttrack-business_service.py")
_bs_spec = importlib.util.spec_from_file_location("lifttrack_bs", _BS_PATH)
bs = importlib.util.module_from_spec(_bs_spec)
_bs_spec.loader.exec_module(bs)
bs.init()

##################################
#Request datastruct
##################################

class facility_create(BaseModel):
    name : str
    location : str = ""
    isRegular : bool = False

class exercise_create(BaseModel):
    name : str
    target : str = ""
    facility_id : str = ""
    weight_type : str = "plate"
    bias : str = "unknown"
    brand : str = ""

class set_create(BaseModel):
    exercise_id : str
    weight : float
    reps : int
    rir : int = 0 # reps in reserve, 0 = failure

class workout_name_update(BaseModel):
    name : str = ""

class lift_goals_update(BaseModel):
    goals : dict # muscle group -> target sets per cycle

class live_coaching_request(BaseModel):
    exercise_id : str
    date : str # dd-mm-yyyy, the workout being coached


##################################
#Helpers
##################################

_DATE_PATTERN = r"^\d{2}-\d{2}-\d{4}$" # day-month-year on 2 char

def _facility_or_404(facility_id:str):
    target = bs.get_facility(facility_id)
    if target is None:
        raise HTTPException(status_code=404, detail=f"facility {facility_id} not found")
    return target

def _exercise_or_404(exercise_id:str):
    target = bs.get_exercise(exercise_id)
    if target is None:
        raise HTTPException(status_code=404, detail=f"exercise {exercise_id} not found")
    return target


##################################
#Live coaching prompt
##################################

_LIVE_COACH_SYSTEM = (
    "You are a live strength coach on a bodybuilding platform. Given the user's "
    "current objective, the session in progress, the exercise being performed and "
    "its personal records, propose the weight, reps and estimated RIR for the NEXT "
    "set of that exercise.\n"
    "Rules:\n"
    "- Default to progressive overload: same weight with more reps, or a slightly "
    "heavier weight (+2.5% to +5%), unless today's sets already show the user is "
    "close to failure (low RIR, reps dropping).\n"
    "- Take today's fatigue into account (sets already done, RIR trend) and stay "
    "consistent with the PR history and the current objective.\n"
    "- Reply in French, concisely: a single recommendation line, then a 1-2 sentence "
    "justification.\n"
    "- First line format: \"<weight> kg × <reps> reps — RIR <n>\".\n"
    "- Plain text only, no markdown formatting.\n"
    "- Never invent data: if something is missing, work with what is given."
)

def _live_coach_objective() -> str:
    """Objectif actuel : roadmap coaching + cibles de volume lift."""
    view = coaching.load_roadmap_view()
    if not view["active"]:
        return "No active coaching roadmap."
    lines = []
    ltg = view.get("long_term_goal") or {}
    if ltg.get("title"):
        target = f" (target {ltg['target_date']})" if ltg.get("target_date") else ""
        lines.append(f"Long-term goal: {ltg['title']}{target}")
        if ltg.get("description"):
            lines.append(f"Detail: {ltg['description']}")
    if view.get("phase"):
        lines.append(f"Phase: {view['phase']}")
    if view.get("strategy"):
        lines.append(f"Strategy: {view['strategy']}")
    macros = [m for m in view.get("macro_goals", []) if m.get("status") in ("in_progress", "upcoming")]
    if macros:
        lines.append("Macro goals: " + "; ".join(f"[{m['status']}] {m['title']}" for m in macros))
    micros = [g for g in view.get("micro_goals", []) if g.get("status") in ("in_progress", "upcoming")]
    if micros:
        lines.append("Micro goals: " + "; ".join(f"[{g['status']}] {g['title']}" for g in micros))
    lift = {g: v for g, v in bs.load_lift_goals().items() if v > 0}
    if lift:
        lines.append("Lift volume goals (target sets per cycle): "
                     + ", ".join(f"{g}: {v}" for g, v in lift.items()))
    return "\n".join(lines) if lines else "No active coaching roadmap."

def _live_coach_session(date:str) -> str:
    """Séance en cours : les sets déjà loggés, dans l'ordre."""
    sets = bs.load_workout(date)
    summary = bs.get_day_summary(date)
    lines = [f"Date: {date}", f"Name: {summary.name or '(unnamed)'}"]
    if not sets:
        lines.append("No set logged yet (session just started).")
    else:
        lines.append("Sets logged so far (in order):")
        for s in sets:
            ex = bs.get_exercise(s.exercise_id)
            name = ex.name if ex else s.exercise_id
            lines.append(f"- {name}: {s.weight} kg × {s.reps} (RIR {s.rir})")
        lines.append(f"Total: {summary.sets} sets, {summary.volume} kg volume")
    return "\n".join(lines)

def _live_coach_exercise(ex:bs.exercise) -> str:
    lines = [f"Name: {ex.name}"]
    if ex.target:
        lines.append(f"Muscle group: {ex.target}")
    if ex.brand:
        lines.append(f"Equipment brand: {ex.brand}")
    lines.append(f"Weight type: {ex.weight_type}")
    if ex.bias != "unknown":
        lines.append(f"Bias: {ex.bias}")
    return "\n".join(lines)

def _live_coach_prs(exercise_id:str) -> str:
    prs = [p for p in bs.get_personal_records() if p.exercise_id == exercise_id]
    if not prs:
        return "No personal record yet for this exercise."
    lines = []
    for p in prs:
        where = " / ".join(x for x in (p.facility, p.brand) if x)
        lines.append(f"PR on {p.name}" + (f" ({where})" if where else "") + ":")
        if p.pr_weight:
            r = p.pr_weight
            lines.append(f"- heaviest: {r.weight} kg × {r.reps} (RIR {r.rir}, {r.date})")
        if p.pr_volume:
            r = p.pr_volume
            lines.append(f"- best volume: {r.weight} kg × {r.reps} = {r.volume} kg (RIR {r.rir}, {r.date})")
    return "\n".join(lines)

def _live_coaching_messages(ex:bs.exercise, date:str) -> list[dict]:
    """Prompt simple : objectif + séance + exo + PRs, puis demande de reco."""
    context = (
        "CURRENT OBJECTIVE:\n" + _live_coach_objective() + "\n\n"
        "CURRENT SESSION:\n" + _live_coach_session(date) + "\n\n"
        "CURRENT EXERCISE:\n" + _live_coach_exercise(ex) + "\n\n"
        "PERSONAL RECORDS (this exercise):\n" + _live_coach_prs(ex.id)
    )
    return [
        {"role": "system", "content": _LIVE_COACH_SYSTEM},
        {"role": "user", "content": context + "\n\nPropose the next set for the current exercise."},
    ]


##################################
#Routes
##################################

router = APIRouter(prefix="/lifttrack", tags=["lifttrack"])

@router.get("/facilities", response_model=list[bs.facility])
def list_facilities():
    return [bs.facility(**data) for data in bs.load_facilities().values()]

@router.post("/facilities", response_model=bs.facility, status_code=201)
def create_facility(payload:facility_create):
    return bs.save_facility(payload.name, payload.location, payload.isRegular)

@router.get("/facilities/{facility_id}", response_model=bs.facility)
def read_facility(facility_id:str):
    return _facility_or_404(facility_id)

@router.put("/facilities/{facility_id}", response_model=bs.facility)
def edit_facility(facility_id:str, payload:facility_create):
    updated = bs.update_facility(facility_id, payload.name, payload.location, payload.isRegular)
    if updated is None:
        raise HTTPException(status_code=404, detail=f"facility {facility_id} not found")
    return updated

@router.delete("/facilities/{facility_id}", status_code=204)
def remove_facility(facility_id:str):
    if not bs.delete_facility(facility_id):
        raise HTTPException(status_code=404, detail=f"facility {facility_id} not found")

@router.get("/exercises", response_model=list[bs.exercise])
def list_exercises(query:str = Query(default="", description="filter by name or muscle group")):
    if query:
        return bs.find_exercises(query)
    return [bs.exercise(**data) for data in bs.load_exercises().values()]

@router.post("/exercises", response_model=bs.exercise, status_code=201)
def create_exercise(payload:exercise_create):
    return bs.save_exercise(payload.name, payload.target, payload.facility_id,
                            payload.weight_type, payload.bias, payload.brand)

@router.get("/exercises/{exercise_id}", response_model=bs.exercise)
def read_exercise(exercise_id:str):
    return _exercise_or_404(exercise_id)

@router.put("/exercises/{exercise_id}", response_model=bs.exercise)
def edit_exercise(exercise_id:str, payload:exercise_create):
    updated = bs.update_exercise(exercise_id, payload.name, payload.target, payload.facility_id,
                                 payload.weight_type, payload.bias, payload.brand)
    if updated is None:
        raise HTTPException(status_code=404, detail=f"exercise {exercise_id} not found")
    return updated

@router.delete("/exercises/{exercise_id}", status_code=204)
def remove_exercise(exercise_id:str):
    if not bs.delete_exercise(exercise_id):
        raise HTTPException(status_code=404, detail=f"exercise {exercise_id} not found")

@router.get("/workouts", response_model=list[str])
def tracked_days():
    return bs.list_tracked_days()

@router.get("/workouts/{date}", response_model=list[bs.set_entry])
def read_workout(date:str = Path(pattern=_DATE_PATTERN)):
    return bs.load_workout(date)

@router.get("/workouts/{date}/summary", response_model=bs.workout_summary)
def workout_summary(date:str = Path(pattern=_DATE_PATTERN)):
    return bs.get_day_summary(date)

@router.put("/workouts/{date}/name", response_model=bs.workout_summary)
def name_workout(payload:workout_name_update, date:str = Path(pattern=_DATE_PATTERN)):
    if not bs.set_workout_name(date, payload.name):
        raise HTTPException(status_code=404, detail=f"no workout logged for {date}")
    return bs.get_day_summary(date)

@router.get("/goals", response_model=dict[str, int])
def read_lift_goals():
    return bs.load_lift_goals()

@router.put("/goals", response_model=dict[str, int])
def edit_lift_goals(payload:lift_goals_update):
    return bs.save_lift_goals(payload.goals)

@router.get("/prs", response_model=list[bs.exercise_pr])
def personal_records():
    return bs.get_personal_records()

@router.post("/live-coaching")
def live_coaching(payload:live_coaching_request):
    """LIVE COACHING : propose la prochaine série (poids, reps, RIR) de
    l'exercice sélectionné, en contexte de l'objectif et de la séance."""
    if not re.match(_DATE_PATTERN, payload.date):
        raise HTTPException(status_code=422, detail=f"invalid date format, expected dd-mm-yyyy")
    exercise = _exercise_or_404(payload.exercise_id)
    try:
        advice = ai.chat_text(_live_coaching_messages(exercise, payload.date))
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))
    return {"advice": advice}

@router.post("/workouts/{date}/sets", response_model=bs.set_entry, status_code=201)
def add_set(payload:set_create, date:str = Path(pattern=_DATE_PATTERN)):
    _exercise_or_404(payload.exercise_id)
    return bs.add_set(date, payload.exercise_id, payload.weight, payload.reps, payload.rir)

@router.delete("/workouts/{date}/sets/{set_id}", status_code=204)
def remove_set(set_id:str, date:str = Path(pattern=_DATE_PATTERN)):
    if not bs.remove_set(date, set_id):
        raise HTTPException(status_code=404, detail=f"set {set_id} not found")

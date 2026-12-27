from pydantic import BaseModel
import os
import json
from uuid import uuid4
from datetime import datetime

BASE_FOLDER = "lifttrack"
WORKOUTS_FOLDER = os.path.join(BASE_FOLDER, "workouts")
FACILITY_BASE = os.path.join(BASE_FOLDER, "facilities.json")
EXERCISE_BASE = os.path.join(BASE_FOLDER, "exercises.json")
GOALS_PATH = "goals.json" # shared with MacroTrack and the check-in roadmap

WEIGHT_TYPES = ["plate", "stack","dumbbell"]
BIASES = ["unknown", "lengthen", "shorten", "mid"]

MUSCLE_GROUPS = ["chest", "lats", "traps", "front delt", "side delt", "rear delt",
                 "biceps", "triceps", "forearms", "abs", "quads", "hamstrings",
                 "glutes", "adductors", "calves", "full body"]

##################################
#datastruct
##################################

class facility(BaseModel):
    id : str
    name : str
    location : str = ""
    isRegular : bool = False

class exercise(BaseModel):
    id : str
    name : str
    target : str = "" # muscle group: chest, lats, legs, shoulders, arms, core, full body
    facility_id : str = ""
    weight_type : str = "plate" # plate | stack
    bias : str = "unknown" # unknown | lengthen | shorten | mid
    brand : str = "" # equipment brand (e.g. Technogym, Rogue), free text

class set_entry(BaseModel):
    id : str
    exercise_id : str
    weight : float
    reps : int
    rir : int = 0 # reps in reserve, 0 = failure

class exercise_summary(BaseModel):
    name : str
    target : str = ""
    sets : int = 0
    volume : float = 0

class workout_summary(BaseModel):
    date : str
    name : str = ""
    sets : int = 0
    volume : float = 0
    exercises : list[exercise_summary]

class pr_record(BaseModel):
    weight : float
    reps : int = 0
    volume : float = 0
    date : str = ""
    rir : int = 0 # reps in reserve of the record set, 0 = failure

class exercise_pr(BaseModel):
    exercise_id : str
    name : str
    target : str = ""
    facility : str = "" # facility name the PR was set at
    brand : str = "" # equipment brand of the exercise
    pr_volume : pr_record | None = None
    pr_weight : pr_record | None = None


##################################
#Services
##################################

def init():
    if not os.path.isdir(BASE_FOLDER):
        os.mkdir(BASE_FOLDER)
    if not os.path.isdir(WORKOUTS_FOLDER):
        os.mkdir(WORKOUTS_FOLDER)
    if not os.path.exists(FACILITY_BASE):
        with open(FACILITY_BASE, "w", encoding='utf-8') as f:
            f.write(r"{}")
    if not os.path.exists(EXERCISE_BASE):
        with open(EXERCISE_BASE, "w", encoding='utf-8') as f:
            f.write(r"{}")

def init_daily_workout(date:str):
    file_path = os.path.join(WORKOUTS_FOLDER, date + ".json")
    if not os.path.exists(file_path):
        with open(file_path, "w", encoding='utf-8') as f:
            f.write(r"{}")

def get_id():
    return str(uuid4()).split('-')[0]

def load_facilities():
    with open(FACILITY_BASE, "r") as f:
        return json.load(f)

def load_exercises():
    with open(EXERCISE_BASE, "r") as f:
        return json.load(f)

##################################
#Facilities
##################################

def save_facility(name:str, location:str = "", isRegular:bool = False) -> facility:
    new = facility(id=get_id(), name=name, location=location, isRegular=isRegular)
    content = load_facilities()
    content[new.id] = new.model_dump()
    with open(FACILITY_BASE, "w", encoding='utf-8') as f:
        json.dump(content, f, ensure_ascii=True, indent=4)
    return new

def get_facility(facility_id:str) -> facility | None:
    data = load_facilities().get(facility_id)
    return facility(**data) if data else None

def update_facility(facility_id:str, name:str, location:str = "", isRegular:bool = False) -> facility | None:
    content = load_facilities()
    if facility_id not in content:
        return None
    updated = facility(id=facility_id, name=name, location=location, isRegular=isRegular)
    content[facility_id] = updated.model_dump()
    with open(FACILITY_BASE, "w", encoding='utf-8') as f:
        json.dump(content, f, ensure_ascii=True, indent=4)
    return updated

def delete_facility(facility_id:str) -> bool:
    content = load_facilities()
    if facility_id not in content:
        return False
    del content[facility_id]
    with open(FACILITY_BASE, "w", encoding='utf-8') as f:
        json.dump(content, f, ensure_ascii=True, indent=4)
    return True

##################################
#Exercises
##################################

def save_exercise(name:str, target:str = "", facility_id:str = "", weight_type:str = "plate", bias:str = "unknown", brand:str = "") -> exercise:
    new = exercise(id=get_id(), name=name, target=target, facility_id=facility_id,
                   weight_type=weight_type, bias=bias, brand=brand)
    content = load_exercises()
    content[new.id] = new.model_dump()
    with open(EXERCISE_BASE, "w", encoding='utf-8') as f:
        json.dump(content, f, ensure_ascii=True, indent=4)
    return new

def get_exercise(exercise_id:str) -> exercise | None:
    data = load_exercises().get(exercise_id)
    return exercise(**data) if data else None

def find_exercises(query:str) -> list[exercise]:
    q = query.lower()
    return [exercise(**d) for d in load_exercises().values()
            if q in d["name"].lower() or q in d["target"].lower() or q in d.get("brand", "").lower()]

def update_exercise(exercise_id:str, name:str, target:str = "", facility_id:str = "",
                    weight_type:str = "plate", bias:str = "unknown", brand:str = "") -> exercise | None:
    content = load_exercises()
    if exercise_id not in content:
        return None
    updated = exercise(id=exercise_id, name=name, target=target, facility_id=facility_id,
                       weight_type=weight_type, bias=bias, brand=brand)
    content[exercise_id] = updated.model_dump()
    with open(EXERCISE_BASE, "w", encoding='utf-8') as f:
        json.dump(content, f, ensure_ascii=True, indent=4)
    return updated

def delete_exercise(exercise_id:str) -> bool:
    content = load_exercises()
    if exercise_id not in content:
        return False
    del content[exercise_id]
    with open(EXERCISE_BASE, "w", encoding='utf-8') as f:
        json.dump(content, f, ensure_ascii=True, indent=4)
    return True

##################################
#Workouts (daily sets)
##################################

def _day_file(date:str) -> str:
    return os.path.join(WORKOUTS_FOLDER, date + ".json")

def load_workout(date:str) -> list[set_entry]:
    file_path = _day_file(date)
    if not os.path.exists(file_path):
        return []
    with open(file_path, "r", encoding='utf-8') as f:
        content = json.load(f)
    return [set_entry(**s) for s in content.get("sets", [])]

def load_workout_name(date:str) -> str:
    file_path = _day_file(date)
    if not os.path.exists(file_path):
        return ""
    with open(file_path, "r", encoding='utf-8') as f:
        content = json.load(f)
    return content.get("name", "")

def set_workout_name(date:str, name:str) -> bool:
    """Name a workout. Only possible once at least one set is logged."""
    file_path = _day_file(date)
    if not os.path.exists(file_path):
        return False
    with open(file_path, "r", encoding='utf-8') as f:
        content = json.load(f)
    content["name"] = name
    with open(file_path, "w", encoding='utf-8') as f:
        json.dump(content, f, ensure_ascii=True, indent=4)
    return True

def save_workout(date:str, sets:list[set_entry], name:str | None = None):
    if name is None:
        name = load_workout_name(date) # keep the existing name on set edits
    with open(_day_file(date), "w", encoding='utf-8') as f:
        json.dump({"date": date, "name": name, "sets": [s.model_dump() for s in sets]},
                  f, ensure_ascii=True, indent=4)

def add_set(date:str, exercise_id:str, weight:float, reps:int, rir:int = 0) -> set_entry:
    init_daily_workout(date)
    entry = set_entry(id=get_id(), exercise_id=exercise_id, weight=weight, reps=reps, rir=rir)
    sets = load_workout(date)
    sets.append(entry)
    save_workout(date, sets)
    return entry

def remove_set(date:str, set_id:str) -> bool:
    sets = load_workout(date)
    remaining = [s for s in sets if s.id != set_id]
    if len(remaining) == len(sets):
        return False
    save_workout(date, remaining)
    return True

def list_tracked_days() -> list[str]:
    days = [f[:-5] for f in os.listdir(WORKOUTS_FOLDER) if f.endswith(".json")]
    return sorted(days, key=lambda d: datetime.strptime(d, "%d-%m-%Y"))

def get_day_summary(date:str) -> workout_summary:
    sets = load_workout(date)
    per_exercise = {}
    for s in sets:
        ex = get_exercise(s.exercise_id)
        key = ex.name if ex else s.exercise_id
        if key not in per_exercise:
            per_exercise[key] = exercise_summary(name=key, target=ex.target if ex else "")
        per_exercise[key].sets += 1
        per_exercise[key].volume = round(per_exercise[key].volume + s.weight * s.reps, 1)
    volume = round(sum(e.volume for e in per_exercise.values()), 1)
    return workout_summary(
        date=date,
        name=load_workout_name(date),
        sets=len(sets),
        volume=volume,
        exercises=list(per_exercise.values()),
    )

def get_personal_records() -> list[exercise_pr]:
    """Scan every tracked day and return the PRs, one entry per
    exercise x facility x brand (a hack squat at gym A on brand X and the same
    exercise at home on brand Y are tracked separately).
    pr_volume = the set with the highest weight x reps, pr_weight = the heaviest set.
    A set with the same weight and reps but more reps in reserve (higher RIR)
    is a stronger performance and replaces the record."""
    prs = {}
    for day in list_tracked_days():
        for s in load_workout(day):
            ex = get_exercise(s.exercise_id)
            key = (s.exercise_id, ex.facility_id if ex else "", ex.brand if ex else "")
            if key not in prs:
                prs[key] = {"pr_volume": None, "pr_weight": None}
            vol = round(s.weight * s.reps, 1)
            record = pr_record(weight=s.weight, reps=s.reps, volume=vol, date=day, rir=s.rir)
            cur = prs[key]["pr_volume"]
            if cur is None or vol > cur.volume or (s.weight == cur.weight and s.reps == cur.reps
                                                   and s.rir > cur.rir):
                prs[key]["pr_volume"] = record
            cur = prs[key]["pr_weight"]
            if cur is None or s.weight > cur.weight or (s.weight == cur.weight and s.reps == cur.reps
                                                        and s.rir > cur.rir):
                prs[key]["pr_weight"] = record
    facilities = load_facilities()
    result = []
    for (exercise_id, facility_id, brand), records in prs.items():
        ex = get_exercise(exercise_id)
        facility_name = facilities.get(facility_id, {}).get("name", "") if facility_id else ""
        result.append(exercise_pr(
            exercise_id=exercise_id,
            name=ex.name if ex else exercise_id,
            target=ex.target if ex else "",
            facility=facility_name,
            brand=brand,
            pr_volume=records["pr_volume"],
            pr_weight=records["pr_weight"],
        ))
    return sorted(result, key=lambda p: (p.name.lower(), p.facility.lower(), p.brand.lower()))


##################################
#Training goals (target sets per cycle per muscle group)
##################################

def load_lift_goals() -> dict:
    """Cibles de sets par cycle par groupe musculaire, stockées dans goals.json
    sous la clé "lift_goals" (0 = pas d'objectif)."""
    if not os.path.exists(GOALS_PATH):
        return {g: 0 for g in MUSCLE_GROUPS}
    with open(GOALS_PATH, "r", encoding="utf-8") as f:
        content = json.load(f)
    stored = content.get("lift_goals", {})
    return {g: int(stored.get(g, 0) or 0) for g in MUSCLE_GROUPS}

def save_lift_goals(goals: dict) -> dict:
    content = {}
    if os.path.exists(GOALS_PATH):
        with open(GOALS_PATH, "r", encoding="utf-8") as f:
            content = json.load(f)
    targets = {g: int(goals.get(g, 0) or 0) for g in MUSCLE_GROUPS}
    content["lift_goals"] = targets
    with open(GOALS_PATH, "w", encoding="utf-8") as f:
        json.dump(content, f, ensure_ascii=True, indent=4)
    return targets


##################################
#Testing
##################################

if __name__ == "__main__":
    init()
    f = save_facility("Basic Fit", "Paris")
    e = save_exercise("Bench press", target="chest", facility_id=f.id, weight_type="plate", bias="mid")
    add_set("19-12-2026", e.id, 100, 8, 2)
    add_set("19-12-2026", e.id, 100, 6, 0)
    print(get_day_summary("19-12-2026").model_dump())

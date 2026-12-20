import importlib.util
import os
from pydantic import BaseModel
from fastapi import APIRouter, HTTPException, Path, Query
from fastapi.responses import Response

# the business service file name contains a dash, so it must be loaded via importlib
_BS_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lifttrack-business_service.py")
_bs_spec = importlib.util.spec_from_file_location("lifttrack_bs", _BS_PATH)
bs = importlib.util.module_from_spec(_bs_spec)
_bs_spec.loader.exec_module(bs)
bs.init()

# the card renderer file name contains a dash, so it must be loaded via importlib
_CARD_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lifttrack-card.py")
_card_spec = importlib.util.spec_from_file_location("lifttrack_card", _CARD_PATH)
card_mod = importlib.util.module_from_spec(_card_spec)
_card_spec.loader.exec_module(card_mod)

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

class set_create(BaseModel):
    exercise_id : str
    weight : float
    reps : int
    rir : int = 0 # reps in reserve, 0 = failure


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
                            payload.weight_type, payload.bias)

@router.get("/exercises/{exercise_id}", response_model=bs.exercise)
def read_exercise(exercise_id:str):
    return _exercise_or_404(exercise_id)

@router.put("/exercises/{exercise_id}", response_model=bs.exercise)
def edit_exercise(exercise_id:str, payload:exercise_create):
    updated = bs.update_exercise(exercise_id, payload.name, payload.target, payload.facility_id,
                                 payload.weight_type, payload.bias)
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

@router.get("/workouts/{date}/card", include_in_schema=False)
def workout_card(date:str = Path(pattern=_DATE_PATTERN)):
    summary = bs.get_day_summary(date)
    if summary.sets == 0:
        raise HTTPException(status_code=404, detail=f"no sets logged for {date}")
    png = card_mod.render_workout_card(date, summary.model_dump())
    filename = f"prform-{date}-workout.png"
    return Response(
        content=png,
        media_type="image/png",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

@router.get("/prs", response_model=list[bs.exercise_pr])
def personal_records():
    return bs.get_personal_records()

@router.post("/workouts/{date}/sets", response_model=bs.set_entry, status_code=201)
def add_set(payload:set_create, date:str = Path(pattern=_DATE_PATTERN)):
    _exercise_or_404(payload.exercise_id)
    return bs.add_set(date, payload.exercise_id, payload.weight, payload.reps, payload.rir)

@router.delete("/workouts/{date}/sets/{set_id}", status_code=204)
def remove_set(set_id:str, date:str = Path(pattern=_DATE_PATTERN)):
    if not bs.remove_set(date, set_id):
        raise HTTPException(status_code=404, detail=f"set {set_id} not found")

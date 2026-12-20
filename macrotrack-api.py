import importlib.util
import os
import shutil
import tempfile
from uuid import uuid4
from pydantic import BaseModel
from fastapi import APIRouter, File, HTTPException, Path, Query, UploadFile
from fastapi.responses import Response

import describe

# the card renderer file name contains a dash, so it must be loaded via importlib
_CARD_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "macrotrack-card.py")
_card_spec = importlib.util.spec_from_file_location("macrotrack_card", _CARD_PATH)
card_mod = importlib.util.module_from_spec(_card_spec)
_card_spec.loader.exec_module(card_mod)

# the business service file name contains a dash, so it must be loaded via importlib
_BS_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "macrotrack-business_service.py")
_bs_spec = importlib.util.spec_from_file_location("macrotrack_bs", _BS_PATH)
bs = importlib.util.module_from_spec(_bs_spec)
_bs_spec.loader.exec_module(bs)
bs.init()

##################################
#Request datastruct
##################################

class food_create(BaseModel):
    name : str
    brand : str = ""
    kcal : float
    fat : float
    protein : float
    carbs : float

class portion_create(BaseModel):
    food_id : str
    portion_size : str # in grams, macros are scaled by portion_size / 100

class meal_create(BaseModel):
    foods : list[portion_create]

class goals_update(BaseModel):
    kcal : float
    fat : float
    protein : float
    carbs : float

class quick_add_create(BaseModel):
    name : str
    kcal : float # per 100g
    fat : float # per 100g
    protein : float # per 100g
    carbs : float # per 100g
    portion_size : str = "100" # in grams, macros are scaled by portion_size / 100

class describe_create(BaseModel):
    description : str

class draft_create(BaseModel):
    name : str
    kcal : float # per 100g
    fat : float # per 100g
    protein : float # per 100g
    carbs : float # per 100g
    portion_size : str = "100" # in grams, macros are scaled by portion_size / 100

class draft_commit(BaseModel):
    date : str
    hour : str = "12"


##################################
#Helpers
##################################

_DATE_PATTERN = r"^\d{2}-\d{2}-\d{4}$" # day-month-year on 2 char

def _food_or_404(food_id:str):
    target = bs.get_food(food_id)
    if target is None:
        raise HTTPException(status_code=404, detail=f"food {food_id} not found")
    return target

def _portion_or_404(payload:portion_create):
    return bs.food_portion(food=_food_or_404(payload.food_id), portion_size=payload.portion_size)


##################################
#Routes
##################################

router = APIRouter(prefix="/macrotrack", tags=["macrotrack"])

@router.get("/foods", response_model=list[bs.food])
def list_foods(query:str = Query(default="", description="filter by name or brand")):
    if query:
        return bs.find_foods(query)
    return [bs.food(**data) for data in bs.load_foods().values()]

class barcode_create(BaseModel):
    code : str

@router.post("/foods", response_model=bs.food, status_code=201)
def create_food(payload:food_create):
    return bs.save_food(payload.name, payload.kcal, payload.fat, payload.protein, payload.carbs, payload.brand)

@router.post("/foods/barcode", response_model=bs.food, status_code=201)
def create_food_from_barcode(payload:barcode_create):
    product = bs.fetch_product_barcode(payload.code)
    if product is None:
        raise HTTPException(status_code=404, detail=f"barcode {payload.code} not found on Open Food Facts")
    return bs.save_food(product["name"], product["kcal"], product["fat"],
                        product["protein"], product["carbs"], product["brand"])

@router.post("/foods/barcode/image", response_model=bs.food, status_code=201)
def create_food_from_barcode_image(image:UploadFile = File(...)):
    tmpdir = tempfile.mkdtemp(prefix="prform_barcode_")
    try:
        path = os.path.join(tmpdir, f"{uuid4().hex}.jpg")
        with open(path, "wb") as f:
            f.write(image.file.read())
        code = bs.decode_barcode_image(path)
        if not code:
            raise HTTPException(status_code=422, detail="no barcode found in the image")
        product = bs.fetch_product_barcode(code)
        if product is None:
            raise HTTPException(status_code=404, detail=f"barcode {code} not found on Open Food Facts")
        return bs.save_food(product["name"], product["kcal"], product["fat"],
                            product["protein"], product["carbs"], product["brand"])
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)

@router.get("/foods/search-products")
def search_products_off(query:str = Query(min_length=1, description="product name to search on Open Food Facts"),
                        limit:int = Query(default=10, ge=1, le=20)):
    try:
        return bs.search_products(query, limit)
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))

@router.get("/foods/{food_id}", response_model=bs.food)
def read_food(food_id:str):
    return _food_or_404(food_id)

@router.put("/foods/{food_id}", response_model=bs.food)
def edit_food(food_id:str, payload:food_create):
    updated = bs.update_food(food_id, payload.name, payload.kcal, payload.fat, payload.protein, payload.carbs, payload.brand)
    if updated is None:
        raise HTTPException(status_code=404, detail=f"food {food_id} not found")
    return updated

@router.delete("/foods/{food_id}", status_code=204)
def remove_food(food_id:str):
    if not bs.delete_food(food_id):
        raise HTTPException(status_code=404, detail=f"food {food_id} not found")

@router.get("/meals", response_model=list[bs.meal])
def list_meals():
    return [bs.meal(**data) for data in bs.load_meals().values()]

@router.post("/meals", response_model=bs.meal, status_code=201)
def create_meal(payload:meal_create):
    return bs.save_meal([_portion_or_404(p) for p in payload.foods])

@router.get("/meals/{meal_id}", response_model=bs.meal)
def read_meal(meal_id:str):
    target = bs.get_meal(meal_id)
    if target is None:
        raise HTTPException(status_code=404, detail=f"meal {meal_id} not found")
    return target

@router.put("/meals/{meal_id}", response_model=bs.meal)
def edit_meal(meal_id:str, payload:meal_create):
    updated = bs.update_meal(meal_id, [_portion_or_404(p) for p in payload.foods])
    if updated is None:
        raise HTTPException(status_code=404, detail=f"meal {meal_id} not found")
    return updated

@router.delete("/meals/{meal_id}", status_code=204)
def remove_meal(meal_id:str):
    if not bs.delete_meal(meal_id):
        raise HTTPException(status_code=404, detail=f"meal {meal_id} not found")

@router.get("/days", response_model=list[str])
def tracked_days():
    return bs.list_tracked_days()

@router.get("/days/{date}", response_model=list[bs.day_entry])
def read_day(date:str = Path(pattern=_DATE_PATTERN)):
    return bs.load_day(date)

@router.get("/days/{date}/summary", response_model=bs.day_summary)
def day_summary(date:str = Path(pattern=_DATE_PATTERN)):
    return bs.get_day_summary(date)

@router.post("/days/{date}/entries", response_model=bs.day_entry, status_code=201)
def add_entry(payload:portion_create, date:str = Path(pattern=_DATE_PATTERN), hour:str = Query(default="12")):
    return bs.add_food(_portion_or_404(payload), date, hour)

@router.post("/days/{date}/quick-add", response_model=bs.day_entry, status_code=201)
def quick_add(payload:quick_add_create, date:str = Path(pattern=_DATE_PATTERN), hour:str = Query(default="12")):
    quick = bs.quick_add(name=payload.name, kcal=payload.kcal, fat=payload.fat,
                         protein=payload.protein, carbs=payload.carbs)
    return bs.quick_add_food(quick, date, hour, portion_size=payload.portion_size)

@router.post("/days/{date}/meals/{meal_id}", response_model=list[bs.day_entry], status_code=201)
def add_meal_to_day(meal_id:str, date:str = Path(pattern=_DATE_PATTERN), hour:str = Query(default="12")):
    if bs.get_meal(meal_id) is None:
        raise HTTPException(status_code=404, detail=f"meal {meal_id} not found")
    return bs.add_meal(meal_id, date, hour)

@router.delete("/days/{date}/entries/{entry_id}", status_code=204)
def remove_day_entry(entry_id:str, date:str = Path(pattern=_DATE_PATTERN)):
    if not bs.remove_entry(date, entry_id):
        raise HTTPException(status_code=404, detail=f"entry {entry_id} not found")

@router.get("/goals", response_model=bs.macros)
def read_goals():
    return bs.load_goals()

@router.put("/goals", response_model=bs.macros)
def update_goals(payload:goals_update):
    return bs.save_goals(payload.kcal, payload.fat, payload.protein, payload.carbs)

@router.post("/describe")
def describe_food(payload:describe_create):
    try:
        return describe.describe_food(payload.description)
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))

@router.get("/draft", response_model=bs.draft_summary)
def read_draft(date:str = Query(pattern=_DATE_PATTERN)):
    return bs.get_draft_summary(date)

@router.post("/draft", response_model=bs.draft_item, status_code=201)
def add_draft_item(payload:draft_create):
    return bs.add_draft_item(payload.name, payload.kcal, payload.fat, payload.protein,
                             payload.carbs, payload.portion_size)

@router.put("/draft/{draft_id}", response_model=bs.draft_item)
def edit_draft_item(draft_id:str, payload:draft_create):
    updated = bs.update_draft_item(draft_id, payload.name, payload.kcal, payload.fat,
                                   payload.protein, payload.carbs, payload.portion_size)
    if updated is None:
        raise HTTPException(status_code=404, detail=f"draft item {draft_id} not found")
    return updated

@router.delete("/draft/{draft_id}", status_code=204)
def remove_draft_item(draft_id:str):
    if not bs.delete_draft_item(draft_id):
        raise HTTPException(status_code=404, detail=f"draft item {draft_id} not found")

@router.post("/draft/commit", response_model=list[bs.day_entry], status_code=201)
def commit_draft(payload:draft_commit):
    return bs.commit_draft(payload.date, payload.hour)

@router.get("/days/{date}/card", include_in_schema=False)
def day_hour_card(date:str = Path(pattern=_DATE_PATTERN), hour:str = Query(pattern=r"^\d{1,2}$")):
    items = [e for e in bs.load_day(date) if int(e.hour) == int(hour)]
    if not items:
        raise HTTPException(status_code=404, detail=f"no entries at {hour}:00 for {date}")
    totals = {"kcal": 0, "fat": 0, "protein": 0, "carbs": 0}
    for e in items:
        totals["kcal"] += e.food.kcal
        totals["fat"] += e.food.fat
        totals["protein"] += e.food.protein
        totals["carbs"] += e.food.carbs
    png = card_mod.render_hour_card(date, hour, totals)
    filename = f"prform-{date}-{int(hour):02d}h.png"
    return Response(
        content=png,
        media_type="image/png",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

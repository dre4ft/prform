from pydantic import BaseModel
import os
import json
from uuid import uuid4
from datetime import datetime

import off_db

BASE_FOLDER = "macrotrack"
DAYS_FOLDER = os.path.join(BASE_FOLDER, "daily_tracking")
FOOD_BASE = os.path.join(BASE_FOLDER, "foods.json")
MEAL_BASE = os.path.join(BASE_FOLDER, "meals.json")
DRAFT_BASE = os.path.join(BASE_FOLDER, "draft.json")
GOAL_BASE = "goals.json"

DEFAULT_GOALS = {"kcal": 2000, "fat": 65, "protein": 120, "carbs": 250}

##################################
#datastruct
##################################

class quick_add(BaseModel):
    name : str
    kcal : float
    fat : float
    protein : float
    carbs : float

class food(BaseModel):
    id : str
    name : str
    brand : str = ""
    description : str = "" # free descriptors, e.g. "fruit", "féculent" — filterable
    kcal : float
    fat : float
    protein : float
    carbs : float

class food_portion(BaseModel):
    food : food
    portion_size : str # in grams, macros are scaled by portion_size / 100

class meal(BaseModel):
    id : str
    name : str = ""
    foods : list[food_portion]

class macros(BaseModel):
    kcal : float = 0
    fat : float = 0
    protein : float = 0
    carbs : float = 0

class day_entry(BaseModel):
    id : str
    hour : str
    portion_size : str
    food : quick_add

class day_summary(BaseModel):
    date : str
    goal : macros
    consumed : macros
    remaining : macros

class draft_item(BaseModel):
    id : str
    name : str
    kcal : float
    fat : float
    protein : float
    carbs : float
    portion_size : str = "100" # macros are per 100g, scaled by portion_size / 100

class draft_summary(BaseModel):
    items : list[draft_item]
    totals : macros
    remaining : macros


##################################
#Services
##################################

def init():
    if not os.path.isdir(BASE_FOLDER):
        os.mkdir(BASE_FOLDER)
    if not os.path.isdir(DAYS_FOLDER):
        os.mkdir(DAYS_FOLDER)
    if not os.path.exists(FOOD_BASE):
        with open(FOOD_BASE,"w",encoding='utf-8') as f:
            f.write(r"{}")
    if not os.path.exists(MEAL_BASE):
        with open(MEAL_BASE,"w",encoding='utf-8') as f:
            f.write(r"{}")
    if not os.path.exists(GOAL_BASE):
        save_goals(**DEFAULT_GOALS)
    if not os.path.exists(DRAFT_BASE):
        with open(DRAFT_BASE, "w", encoding='utf-8') as f:
            json.dump({"items": []}, f, ensure_ascii=True, indent=4)

def init_daily_tracking(date:str):
    filename = date+".json"
    file_path = os.path.join(DAYS_FOLDER,filename)
    if not os.path.exists(file_path):
        with open(file_path,"w",encoding='utf-8') as f:
            f.write(r"{}")

def get_id():
    return str(uuid4()).split('-')[0]

def load_foods():
    with open(FOOD_BASE,"r") as f :
        return json.load(f)

def load_meals():
    with open(MEAL_BASE,"r") as f :
        return json.load(f)

##################################
#Foods & meals CRUD
##################################

def save_food(name:str,kcal:float,fat:float,protein:float,carbs:float, brand:str = "", description:str = "") -> food:
    id = get_id()
    new_food = food(id=id,name=name,brand=brand,description=description,
                    kcal=kcal,protein=protein,fat=fat,carbs=carbs)
    content = load_foods()
    content[id] = new_food.model_dump()
    with open(FOOD_BASE,"w", encoding='utf-8') as f:
        json.dump(content,f,ensure_ascii=True, indent=4)
    return new_food

def _product_macros(data: dict, fallback_name: str = "Product") -> dict:
    nutriments = data.get("nutriments") or {}
    def value(*keys):
        for k in keys:
            v = nutriments.get(k)
            if isinstance(v, (int, float)):
                return int(round(v))
        return 0
    return {
        "code": str(data.get("code", "")),
        "name": (data.get("product_name") or fallback_name).strip(),
        "brand": (data.get("brands") or "").split(",")[0].strip(),
        "kcal": value("energy-kcal_100g", "energy-kcal"),
        "fat": value("fat_100g", "fat"),
        "protein": value("proteins_100g", "proteins"),
        "carbs": value("carbohydrates_100g", "carbohydrates"),
    }

def fetch_product_barcode(code:str) -> dict | None:
    """Look up a product on Open Food Facts and return its macros per 100g,
    or None if the barcode is unknown. Falls back to the local offline database
    only when the online service is unreachable (network error, timeout...)."""
    import openfoodfacts
    api = openfoodfacts.API(user_agent="PRFORM/1.0 (personal use)")
    try:
        data = api.product.get(code, fields=["code", "product_name", "brands", "nutriments"])
    except Exception:
        return off_db.fetch_barcode(code) if off_db.available() else None
    if not data or not data.get("code"):
        return None
    return _product_macros(data, fallback_name=f"Product {code}")

def decode_barcode_image(image_path:str) -> str | None:
    """Extract the first barcode from an image using OCR, or None if no barcode is found."""
    import zxingcpp
    from PIL import Image
    results = zxingcpp.read_barcodes(Image.open(image_path))
    return results[0].text if results else None

def search_products(query:str, limit:int = 10) -> list[dict]:
    """Search products on Open Food Facts by name and return candidates
    with their macros per 100g (not added to the database). The local offline
    database is used only as a fallback when the online search definitively
    fails after its retries."""
    import time
    import openfoodfacts
    api = openfoodfacts.API(user_agent="PRFORM/1.0 (personal use)")
    last_error = None
    for attempt in range(3): # the OFF API is occasionally flaky, retry a few times
        try:
            results = api.product.text_search(query, page_size=limit)
            return [_product_macros(p) for p in (results.get("products") or []) if p.get("code")]
        except Exception as e:
            last_error = e
            time.sleep(3)
    if off_db.available():
        # online search did not succeed: use the offline database
        return off_db.search(query, limit)
    raise RuntimeError(f"Open Food Facts search failed: {last_error}")

def get_food(food_id:str) -> food | None:
    data = load_foods().get(food_id)
    return food(**data) if data else None

def find_foods(query:str) -> list[food]:
    q = query.lower()
    return [food(**data) for data in load_foods().values()
            if q in data["name"].lower() or q in data["brand"].lower()
            or q in data.get("description", "").lower()]

def update_food(food_id:str, name:str, kcal:float, fat:float, protein:float, carbs:float, brand:str = "", description:str = "") -> food | None:
    content = load_foods()
    if food_id not in content:
        return None
    updated = food(id=food_id, name=name, brand=brand, description=description,
                   kcal=kcal, fat=fat, protein=protein, carbs=carbs)
    content[food_id] = updated.model_dump()
    with open(FOOD_BASE,"w", encoding='utf-8') as f:
        json.dump(content,f,ensure_ascii=True, indent=4)
    return updated

def delete_food(food_id:str) -> bool:
    content = load_foods()
    if food_id not in content:
        return False
    del content[food_id]
    with open(FOOD_BASE,"w", encoding='utf-8') as f:
        json.dump(content,f,ensure_ascii=True, indent=4)
    return True

def save_meal(name:str, foods : list[food_portion]) -> meal:
    id = get_id()
    new_meal = meal(id=id, name=name, foods=foods)
    content = load_meals()
    content[id] = new_meal.model_dump()
    with open(MEAL_BASE,"w", encoding='utf-8') as f:
        json.dump(content,f,ensure_ascii=True, indent=4)
    return new_meal

def get_meal(meal_id:str) -> meal | None:
    data = load_meals().get(meal_id)
    return meal(**data) if data else None

def update_meal(meal_id:str, name:str, foods:list[food_portion]) -> meal | None:
    content = load_meals()
    if meal_id not in content:
        return None
    updated = meal(id=meal_id, name=name, foods=foods)
    content[meal_id] = updated.model_dump()
    with open(MEAL_BASE,"w", encoding='utf-8') as f:
        json.dump(content,f,ensure_ascii=True, indent=4)
    return updated

def delete_meal(meal_id:str) -> bool:
    content = load_meals()
    if meal_id not in content:
        return False
    del content[meal_id]
    with open(MEAL_BASE,"w", encoding='utf-8') as f:
        json.dump(content,f,ensure_ascii=True, indent=4)
    return True

##################################
#Portion & daily tracking
##################################

def parse_portion(portion_size:str) -> float:
    cleaned = portion_size.strip().lower().replace("g","").replace(",",".")
    try:
        grams = float(cleaned)
    except ValueError:
        grams = 100.0
    return grams / 100

def calculate(portion) -> quick_add:
    base = portion.food if isinstance(portion.food, food) else food(**portion.food)
    multiplier = parse_portion(portion.portion_size)
    return quick_add(
        name=base.name,
        kcal=round(base.kcal * multiplier, 1),
        fat=round(base.fat * multiplier, 1),
        protein=round(base.protein * multiplier, 1),
        carbs=round(base.carbs * multiplier, 1),
    )

def _day_file(date:str) -> str:
    return os.path.join(DAYS_FOLDER, date+".json")

def load_day(date:str) -> list[day_entry]:
    file_path = _day_file(date)
    if not os.path.exists(file_path):
        return []
    with open(file_path,"r", encoding='utf-8') as f:
        content = json.load(f)
    return [day_entry(**entry) for entry in content.get("entries",[])]

def save_day(date:str, entries:list[day_entry]):
    with open(_day_file(date),"w", encoding='utf-8') as f:
        json.dump({"date": date, "entries":[e.model_dump() for e in entries]}, f, ensure_ascii=True, indent=4)

def add_food(portion, date:str, hour:str = "12") -> day_entry: # date is day-month-year on 2 char
    init_daily_tracking(date)
    portion = portion if isinstance(portion, food_portion) else food_portion(**portion)
    entry = day_entry(
        id=get_id(),
        hour=hour,
        portion_size=portion.portion_size,
        food=calculate(portion),
    )
    entries = load_day(date)
    entries.append(entry)
    save_day(date, entries)
    return entry

def add_meal(meal_id:str, date:str, hour:str = "12", meal_portion:float = 1) -> list[day_entry]:
    """Log every food of a meal, scaled by the meal portion (1 = whole meal,
    2 = double, 0.5 = half) on top of each food's own portion."""
    target = get_meal(meal_id)
    if target is None:
        return []
    entries = []
    for portion in target.foods:
        grams = parse_portion(portion.portion_size) * 100 * meal_portion
        scaled = food_portion(food=portion.food, portion_size=str(round(grams, 2)))
        entries.append(add_food(scaled, date, hour))
    return entries

def quick_add_food(quick:quick_add, date:str, hour:str = "12", portion_size:str = "100") -> day_entry:
    """Log a quick-add food: macros are per 100g, scaled by portion_size / 100."""
    new_food = food(id=get_id(), name=quick.name, kcal=quick.kcal,
                    fat=quick.fat, protein=quick.protein, carbs=quick.carbs)
    return add_food(food_portion(food=new_food, portion_size=portion_size), date, hour)

def remove_entry(date:str, entry_id:str) -> bool:
    entries = load_day(date)
    remaining = [e for e in entries if e.id != entry_id]
    if len(remaining) == len(entries):
        return False
    save_day(date, remaining)
    return True

def list_tracked_days() -> list[str]:
    days = [f[:-5] for f in os.listdir(DAYS_FOLDER) if f.endswith(".json")]
    return sorted(days, key=lambda d: datetime.strptime(d, "%d-%m-%Y"))

##################################
#Goals & summary
##################################

def load_goals() -> macros:
    with open(GOAL_BASE,"r", encoding='utf-8') as f:
        content = json.load(f)
    return macros(**content.get("food_goal", DEFAULT_GOALS))

def save_goals(kcal:float, fat:float, protein:float, carbs:float) -> macros:
    goal = macros(kcal=kcal, fat=fat, protein=protein, carbs=carbs)
    # preserve other keys of goals.json (e.g. the check-in roadmap)
    content = {}
    if os.path.exists(GOAL_BASE):
        with open(GOAL_BASE, "r", encoding='utf-8') as f:
            content = json.load(f)
    content["food_goal"] = goal.model_dump()
    with open(GOAL_BASE,"w", encoding='utf-8') as f:
        json.dump(content, f, ensure_ascii=True, indent=4)
    return goal

def get_day_summary(date:str) -> day_summary:
    consumed = macros()
    for entry in load_day(date):
        consumed.kcal = round(consumed.kcal + entry.food.kcal, 1)
        consumed.fat = round(consumed.fat + entry.food.fat, 1)
        consumed.protein = round(consumed.protein + entry.food.protein, 1)
        consumed.carbs = round(consumed.carbs + entry.food.carbs, 1)
    goal = load_goals()
    remaining = macros(
        kcal=round(goal.kcal - consumed.kcal, 1),
        fat=round(goal.fat - consumed.fat, 1),
        protein=round(goal.protein - consumed.protein, 1),
        carbs=round(goal.carbs - consumed.carbs, 1),
    )
    return day_summary(date=date, goal=goal, consumed=consumed, remaining=remaining)


##################################
#Draft (foods prepared but not logged yet)
##################################

def load_draft() -> list[draft_item]:
    with open(DRAFT_BASE, "r", encoding='utf-8') as f:
        content = json.load(f)
    return [draft_item(**item) for item in content.get("items", [])]

def save_draft(items:list[draft_item]):
    with open(DRAFT_BASE, "w", encoding='utf-8') as f:
        json.dump({"items": [i.model_dump() for i in items]}, f, ensure_ascii=True, indent=4)

def add_draft_item(name:str, kcal:float, fat:float, protein:float, carbs:float, portion_size:str = "100") -> draft_item:
    item = draft_item(id=get_id(), name=name, kcal=kcal, fat=fat, protein=protein,
                      carbs=carbs, portion_size=portion_size)
    items = load_draft()
    items.append(item)
    save_draft(items)
    return item

def update_draft_item(draft_id:str, name:str, kcal:float, fat:float, protein:float, carbs:float,
                      portion_size:str = "100") -> draft_item | None:
    items = load_draft()
    for i, item in enumerate(items):
        if item.id == draft_id:
            updated = draft_item(id=draft_id, name=name, kcal=kcal, fat=fat, protein=protein,
                                 carbs=carbs, portion_size=portion_size)
            items[i] = updated
            save_draft(items)
            return updated
    return None

def delete_draft_item(draft_id:str) -> bool:
    items = load_draft()
    remaining = [i for i in items if i.id != draft_id]
    if len(remaining) == len(items):
        return False
    save_draft(remaining)
    return True

def draft_totals(items:list[draft_item]) -> macros:
    totals = macros()
    for i in items:
        multiplier = parse_portion(i.portion_size)
        totals.kcal = round(totals.kcal + i.kcal * multiplier, 1)
        totals.fat = round(totals.fat + i.fat * multiplier, 1)
        totals.protein = round(totals.protein + i.protein * multiplier, 1)
        totals.carbs = round(totals.carbs + i.carbs * multiplier, 1)
    return totals

def get_draft_summary(date:str) -> draft_summary:
    """Draft items plus the calories that would remain on the day's goal
    if all draft items were logged on that date."""
    items = load_draft()
    totals = draft_totals(items)
    day = get_day_summary(date)
    remaining = macros(
        kcal=round(day.goal.kcal - day.consumed.kcal - totals.kcal, 1),
        fat=round(day.goal.fat - day.consumed.fat - totals.fat, 1),
        protein=round(day.goal.protein - day.consumed.protein - totals.protein, 1),
        carbs=round(day.goal.carbs - day.consumed.carbs - totals.carbs, 1),
    )
    return draft_summary(items=items, totals=totals, remaining=remaining)

def commit_draft(date:str, hour:str = "12") -> list[day_entry]:
    """Log every draft item into the day's tracking and empty the draft."""
    items = load_draft()
    entries = [quick_add_food(quick_add(
        name=i.name, kcal=i.kcal, fat=i.fat, protein=i.protein, carbs=i.carbs,
    ), date, hour, portion_size=i.portion_size) for i in items]
    save_draft([])
    return entries


##################################
#Testing
##################################

if __name__ == "__main__" :
    init()
    save_food("rice",340,0,11,80)
    today = datetime.now().strftime("%d-%m-%Y")
    quick_add_food(quick_add(name="protein shake", kcal=220, fat=5, protein=30, carbs=12), today, hour="09")
    print(get_day_summary(today).model_dump())

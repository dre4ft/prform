from pydantic import BaseModel
import os
import json
from uuid import uuid4
from datetime import datetime

BASE_FOLDER = "macrotrack"
DAYS_FOLDER = os.path.join(BASE_FOLDER, "daily_tracking")
FOOD_BASE = os.path.join(BASE_FOLDER, "foods.json")
MEAL_BASE = os.path.join(BASE_FOLDER, "meals.json")
GOAL_BASE = "goals.json"

DEFAULT_GOALS = {"kcal": 2000, "fat": 65, "protein": 120, "carbs": 250}

##################################
#datastruct
##################################

class quick_add(BaseModel):
    name : str
    kcal : int
    fat : int
    protein : int
    carbs : int

class food(BaseModel):
    id : str
    name : str
    brand : str = ""
    kcal : int
    fat : int
    protein : int
    carbs : int

class food_portion(BaseModel):
    food : food
    portion_size : str # in grams, macros are scaled by portion_size / 100

class meal(BaseModel):
    id : str
    foods : list[food_portion]

class macros(BaseModel):
    kcal : int = 0
    fat : int = 0
    protein : int = 0
    carbs : int = 0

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

def save_food(name:str,kcal:int,fat:int,protein:int,carbs:int, brand:str = "") -> food:
    id = get_id()
    new_food = food(id=id,name=name,brand=brand,kcal=kcal,protein=protein,fat=fat,carbs=carbs)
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
    or None if the barcode is unknown."""
    import openfoodfacts
    api = openfoodfacts.API(user_agent="PRFORM/1.0 (personal use)")
    data = api.product.get(code, fields=["code", "product_name", "brands", "nutriments"])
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
    with their macros per 100g (not added to the database)."""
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
    raise RuntimeError(f"Open Food Facts search failed: {last_error}")

def get_food(food_id:str) -> food | None:
    data = load_foods().get(food_id)
    return food(**data) if data else None

def find_foods(query:str) -> list[food]:
    q = query.lower()
    return [food(**data) for data in load_foods().values()
            if q in data["name"].lower() or q in data["brand"].lower()]

def update_food(food_id:str, name:str, kcal:int, fat:int, protein:int, carbs:int, brand:str = "") -> food | None:
    content = load_foods()
    if food_id not in content:
        return None
    updated = food(id=food_id, name=name, brand=brand, kcal=kcal, fat=fat, protein=protein, carbs=carbs)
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

def save_meal(foods : list[food_portion]) -> meal:
    id = get_id()
    new_meal = meal(id=id,foods=foods)
    content = load_meals()
    content[id] = new_meal.model_dump()
    with open(MEAL_BASE,"w", encoding='utf-8') as f:
        json.dump(content,f,ensure_ascii=True, indent=4)
    return new_meal

def get_meal(meal_id:str) -> meal | None:
    data = load_meals().get(meal_id)
    return meal(**data) if data else None

def update_meal(meal_id:str, foods:list[food_portion]) -> meal | None:
    content = load_meals()
    if meal_id not in content:
        return None
    updated = meal(id=meal_id, foods=foods)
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
        kcal=round_half_up(base.kcal * multiplier),
        fat=round_half_up(base.fat * multiplier),
        protein=round_half_up(base.protein * multiplier),
        carbs=round_half_up(base.carbs * multiplier),
    )

def round_half_up(value:float) -> int:
    return int(value + 0.5)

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

def add_meal(meal_id:str, date:str, hour:str = "12") -> list[day_entry]:
    target = get_meal(meal_id)
    if target is None:
        return []
    return [add_food(portion, date, hour) for portion in target.foods]

def quick_add_food(quick:quick_add, date:str, hour:str = "12") -> day_entry:
    new_food = food(id=get_id(), name=quick.name, kcal=quick.kcal,
                    fat=quick.fat, protein=quick.protein, carbs=quick.carbs)
    return add_food(food_portion(food=new_food, portion_size="100"), date, hour)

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

def save_goals(kcal:int, fat:int, protein:int, carbs:int) -> macros:
    goal = macros(kcal=kcal, fat=fat, protein=protein, carbs=carbs)
    with open(GOAL_BASE,"w", encoding='utf-8') as f:
        json.dump({"food_goal": goal.model_dump()}, f, ensure_ascii=True, indent=4)
    return goal

def get_day_summary(date:str) -> day_summary:
    consumed = macros()
    for entry in load_day(date):
        consumed.kcal += entry.food.kcal
        consumed.fat += entry.food.fat
        consumed.protein += entry.food.protein
        consumed.carbs += entry.food.carbs
    goal = load_goals()
    remaining = macros(
        kcal=goal.kcal - consumed.kcal,
        fat=goal.fat - consumed.fat,
        protein=goal.protein - consumed.protein,
        carbs=goal.carbs - consumed.carbs,
    )
    return day_summary(date=date, goal=goal, consumed=consumed, remaining=remaining)


##################################
#Testing
##################################

if __name__ == "__main__" :
    init()
    save_food("rice",340,0,11,80)
    today = datetime.now().strftime("%d-%m-%Y")
    quick_add_food(quick_add(name="protein shake", kcal=220, fat=5, protein=30, carbs=12), today, hour="09")
    print(get_day_summary(today).model_dump())

import importlib.util
import json
import os

# the business service file name contains a dash, so it must be loaded via importlib
_BS_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "macrotrack-business_service.py")
_bs_spec = importlib.util.spec_from_file_location("macrotrack_bs", _BS_PATH)
bs = importlib.util.module_from_spec(_bs_spec)
_bs_spec.loader.exec_module(bs)
bs.init()


##################################
#Tool definitions (OpenAI format)
##################################

def _fn(name: str, description: str, properties: dict, required: list[str] | None = None) -> dict:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": required or [],
                "additionalProperties": False,
            },
        },
    }

_DATE_HELP = "Day in dd-mm-yyyy format (e.g. 19-12-2026)"
_HOUR_HELP = "Hour of the day from 0 to 23"
_PORTION_HELP = "Portion in grams; macros are scaled by portion / 100"

TOOLS = [
    _fn("search_foods",
        "Search the food database by name, brand or description. Returns foods with their macros per 100g. An empty query returns all foods.",
        {"query": {"type": "string", "description": "Search term matched against food name, brand or description"}},
        required=["query"]),
    _fn("create_food",
        "Add a new food to the database. All macro values are per 100g.",
        {
            "name": {"type": "string", "description": "Name of the food"},
            "brand": {"type": "string", "description": "Brand of the food, optional"},
            "description": {"type": "string", "description": "Free descriptors (e.g. fruit, féculent), optional and filterable"},
            "kcal": {"type": "integer", "description": "Calories per 100g"},
            "fat": {"type": "integer", "description": "Fat in grams per 100g"},
            "protein": {"type": "integer", "description": "Protein in grams per 100g"},
            "carbs": {"type": "integer", "description": "Carbs in grams per 100g"},
        },
        required=["name", "kcal", "fat", "protein", "carbs"]),
    _fn("get_food",
        "Get a single food by its id.",
        {"food_id": {"type": "string", "description": "Id of the food"}},
        required=["food_id"]),
    _fn("update_food",
        "Update an existing food. All macro values are per 100g.",
        {
            "food_id": {"type": "string", "description": "Id of the food to update"},
            "name": {"type": "string", "description": "New name of the food"},
            "brand": {"type": "string", "description": "New brand of the food, optional"},
            "description": {"type": "string", "description": "New free descriptors (e.g. fruit, féculent), optional"},
            "kcal": {"type": "integer", "description": "Calories per 100g"},
            "fat": {"type": "integer", "description": "Fat in grams per 100g"},
            "protein": {"type": "integer", "description": "Protein in grams per 100g"},
            "carbs": {"type": "integer", "description": "Carbs in grams per 100g"},
        },
        required=["food_id", "name", "kcal", "fat", "protein", "carbs"]),
    _fn("add_food_by_barcode",
        "Look up a product on Open Food Facts by its barcode and add it to the food database "
        "with its macros per 100g.",
        {"code": {"type": "string", "description": "Product barcode (EAN-13 or similar)"}},
        required=["code"]),
    _fn("search_products_by_name",
        "Search products on Open Food Facts by name and return candidates with their macros "
        "per 100g (they are not added to the database). Use add_food_by_barcode with a candidate "
        "code to add one to the database.",
        {"query": {"type": "string", "description": "Product name to search"}},
        required=["query"]),
    _fn("delete_food",
        "Delete a food from the database.",
        {"food_id": {"type": "string", "description": "Id of the food"}},
        required=["food_id"]),
    _fn("list_meals",
        "List all saved meals with their foods and portions.",
        {}),
    _fn("create_meal",
        "Create a saved meal from a list of foods and portion sizes in grams.",
        {"name": {"type": "string", "description": "Name of the meal, optional"},
         "foods": {
            "type": "array",
            "description": "Foods composing the meal",
            "items": {
                "type": "object",
                "properties": {
                    "food_id": {"type": "string", "description": "Id of the food"},
                    "portion_size": {"type": "string", "description": _PORTION_HELP},
                },
                "required": ["food_id", "portion_size"],
                "additionalProperties": False,
            },
        }},
        required=["foods"]),
    _fn("get_meal",
        "Get a single saved meal by its id.",
        {"meal_id": {"type": "string", "description": "Id of the meal"}},
        required=["meal_id"]),
    _fn("update_meal",
        "Replace the name and/or foods of an existing meal.",
        {
            "meal_id": {"type": "string", "description": "Id of the meal to update"},
            "name": {"type": "string", "description": "New name of the meal, optional"},
            "foods": {
                "type": "array",
                "description": "New foods composing the meal",
                "items": {
                    "type": "object",
                    "properties": {
                        "food_id": {"type": "string", "description": "Id of the food"},
                        "portion_size": {"type": "string", "description": _PORTION_HELP},
                    },
                    "required": ["food_id", "portion_size"],
                    "additionalProperties": False,
                },
            },
        },
        required=["meal_id", "foods"]),
    _fn("delete_meal",
        "Delete a saved meal.",
        {"meal_id": {"type": "string", "description": "Id of the meal"}},
        required=["meal_id"]),
    _fn("log_food",
        f"Log a food portion to a day's tracking. The logged macros are calculated from the portion size.",
        {
            "date": {"type": "string", "description": _DATE_HELP},
            "food_id": {"type": "string", "description": "Id of the food to log"},
            "portion_size": {"type": "string", "description": _PORTION_HELP},
            "hour": {"type": "string", "description": _HOUR_HELP},
        },
        required=["date", "food_id", "portion_size"]),
    _fn("log_meal",
        "Log every food of a saved meal to a day's tracking, optionally scaled by a "
        "meal portion (1 = whole meal, 2 = double, 0.5 = half).",
        {
            "date": {"type": "string", "description": _DATE_HELP},
            "meal_id": {"type": "string", "description": "Id of the meal to log"},
            "portion": {"type": "number", "description": "Meal portion multiplier, default 1"},
            "hour": {"type": "string", "description": _HOUR_HELP},
        },
        required=["date", "meal_id"]),
    _fn("log_quick_add",
        "Log calories and macros directly to a day without an existing food (quick add).",
        {
            "date": {"type": "string", "description": _DATE_HELP},
            "name": {"type": "string", "description": "Label of the logged item"},
            "kcal": {"type": "integer", "description": "Calories"},
            "fat": {"type": "integer", "description": "Fat in grams"},
            "protein": {"type": "integer", "description": "Protein in grams"},
            "carbs": {"type": "integer", "description": "Carbs in grams"},
            "hour": {"type": "string", "description": _HOUR_HELP},
        },
        required=["date", "name", "kcal", "fat", "protein", "carbs"]),
    _fn("remove_entry",
        "Remove a logged entry from a day's tracking.",
        {
            "date": {"type": "string", "description": _DATE_HELP},
            "entry_id": {"type": "string", "description": "Id of the entry to remove"},
        },
        required=["date", "entry_id"]),
    _fn("get_day",
        "Get all logged entries for a day.",
        {"date": {"type": "string", "description": _DATE_HELP}},
        required=["date"]),
    _fn("get_day_summary",
        "Get the macro summary of a day: consumed, goal and remaining for kcal, fat, protein and carbs.",
        {"date": {"type": "string", "description": _DATE_HELP}},
        required=["date"]),
    _fn("list_tracked_days",
        "List all dates that have tracking data, sorted chronologically.",
        {}),
    _fn("get_goals",
        "Get the daily macro goals.",
        {}),
    _fn("update_goals",
        "Update the daily macro goals.",
        {
            "kcal": {"type": "integer", "description": "Daily calorie goal"},
            "fat": {"type": "integer", "description": "Daily fat goal in grams"},
            "protein": {"type": "integer", "description": "Daily protein goal in grams"},
            "carbs": {"type": "integer", "description": "Daily carbs goal in grams"},
        },
        required=["kcal", "fat", "protein", "carbs"]),
]


##################################
#Tool execution
##################################

def _dump(obj):
    if isinstance(obj, list):
        return [o.model_dump() if hasattr(o, "model_dump") else o for o in obj]
    if hasattr(obj, "model_dump"):
        return obj.model_dump()
    return obj

def _food_or_error(food_id: str):
    target = bs.get_food(food_id)
    if target is None:
        raise ValueError(f"food {food_id} not found")
    return target

def _portions(foods: list[dict]) -> list:
    return [bs.food_portion(food=_food_or_error(p["food_id"]), portion_size=str(p["portion_size"]))
            for p in foods]

def _handle_search_foods(args):
    query = str(args.get("query", "")).strip()
    foods = bs.find_foods(query) if query else [bs.food(**d) for d in bs.load_foods().values()]
    return {"foods": _dump(foods)}

def _handle_create_food(args):
    return {"food": _dump(bs.save_food(
        name=str(args["name"]),
        brand=str(args.get("brand", "")),
        description=str(args.get("description", "")),
        kcal=int(args["kcal"]),
        fat=int(args["fat"]),
        protein=int(args["protein"]),
        carbs=int(args["carbs"]),
    ))}

def _handle_get_food(args):
    return {"food": _dump(_food_or_error(str(args["food_id"])))}

def _handle_update_food(args):
    updated = bs.update_food(
        food_id=str(args["food_id"]),
        name=str(args["name"]),
        brand=str(args.get("brand", "")),
        description=str(args.get("description", "")),
        kcal=int(args["kcal"]),
        fat=int(args["fat"]),
        protein=int(args["protein"]),
        carbs=int(args["carbs"]),
    )
    if updated is None:
        raise ValueError(f"food {args['food_id']} not found")
    return {"food": _dump(updated)}

def _handle_add_food_by_barcode(args):
    product = bs.fetch_product_barcode(str(args["code"]))
    if product is None:
        raise ValueError(f"barcode {args['code']} not found on Open Food Facts")
    food = bs.save_food(product["name"], product["kcal"], product["fat"],
                        product["protein"], product["carbs"], product["brand"])
    return {"food": _dump(food)}

def _handle_search_products_by_name(args):
    return {"products": bs.search_products(str(args["query"]))}

def _handle_delete_food(args):
    return {"deleted": bs.delete_food(str(args["food_id"]))}

def _handle_list_meals(args):
    return {"meals": [bs.meal(**d).model_dump() for d in bs.load_meals().values()]}

def _handle_create_meal(args):
    return {"meal": _dump(bs.save_meal(str(args.get("name", "")), _portions(args["foods"])))}

def _handle_get_meal(args):
    target = bs.get_meal(str(args["meal_id"]))
    if target is None:
        raise ValueError(f"meal {args['meal_id']} not found")
    return {"meal": _dump(target)}

def _handle_update_meal(args):
    updated = bs.update_meal(str(args["meal_id"]), str(args.get("name", "")), _portions(args["foods"]))
    if updated is None:
        raise ValueError(f"meal {args['meal_id']} not found")
    return {"meal": _dump(updated)}

def _handle_delete_meal(args):
    return {"deleted": bs.delete_meal(str(args["meal_id"]))}

def _handle_log_food(args):
    portion = bs.food_portion(food=_food_or_error(str(args["food_id"])),
                              portion_size=str(args["portion_size"]))
    return {"entry": _dump(bs.add_food(portion, str(args["date"]), str(args.get("hour", "12"))))}

def _handle_log_meal(args):
    if bs.get_meal(str(args["meal_id"])) is None:
        raise ValueError(f"meal {args['meal_id']} not found")
    return {"entries": _dump(bs.add_meal(str(args["meal_id"]), str(args["date"]),
                                         str(args.get("hour", "12")),
                                         float(args.get("portion", 1))))}

def _handle_log_quick_add(args):
    quick = bs.quick_add(
        name=str(args["name"]),
        kcal=int(args["kcal"]),
        fat=int(args["fat"]),
        protein=int(args["protein"]),
        carbs=int(args["carbs"]),
    )
    return {"entry": _dump(bs.quick_add_food(quick, str(args["date"]), str(args.get("hour", "12"))))}

def _handle_remove_entry(args):
    return {"removed": bs.remove_entry(str(args["date"]), str(args["entry_id"]))}

def _handle_get_day(args):
    return {"entries": _dump(bs.load_day(str(args["date"])))}

def _handle_get_day_summary(args):
    return _dump(bs.get_day_summary(str(args["date"])))

def _handle_list_tracked_days(args):
    return {"days": bs.list_tracked_days()}

def _handle_get_goals(args):
    return _dump(bs.load_goals())

def _handle_update_goals(args):
    return _dump(bs.save_goals(
        kcal=int(args["kcal"]),
        fat=int(args["fat"]),
        protein=int(args["protein"]),
        carbs=int(args["carbs"]),
    ))

_HANDLERS = {
    "search_foods": _handle_search_foods,
    "create_food": _handle_create_food,
    "get_food": _handle_get_food,
    "update_food": _handle_update_food,
    "add_food_by_barcode": _handle_add_food_by_barcode,
    "search_products_by_name": _handle_search_products_by_name,
    "delete_food": _handle_delete_food,
    "list_meals": _handle_list_meals,
    "create_meal": _handle_create_meal,
    "get_meal": _handle_get_meal,
    "update_meal": _handle_update_meal,
    "delete_meal": _handle_delete_meal,
    "log_food": _handle_log_food,
    "log_meal": _handle_log_meal,
    "log_quick_add": _handle_log_quick_add,
    "remove_entry": _handle_remove_entry,
    "get_day": _handle_get_day,
    "get_day_summary": _handle_get_day_summary,
    "list_tracked_days": _handle_list_tracked_days,
    "get_goals": _handle_get_goals,
    "update_goals": _handle_update_goals,
}

def knows_tool(name: str) -> bool:
    return name in _HANDLERS

def call_tool(name: str, arguments: dict) -> dict:
    """Execute a tool by name with its arguments and return a JSON-serializable result."""
    handler = _HANDLERS.get(name)
    if handler is None:
        return {"error": f"unknown tool: {name}"}
    try:
        return handler(arguments or {})
    except Exception as e:
        return {"error": str(e)}

def execute_tool_call(tool_call) -> dict:
    """Execute an OpenAI tool_call object (id + function.name + function.arguments)
    and return the matching {"role": "tool", ...} message."""
    arguments = tool_call.function.arguments
    if isinstance(arguments, str):
        try:
            arguments = json.loads(arguments)
        except json.JSONDecodeError:
            return {
                "role": "tool",
                "tool_call_id": tool_call.id,
                "content": json.dumps({"error": "arguments are not valid JSON"}),
            }
    result = call_tool(tool_call.function.name, arguments)
    return {
        "role": "tool",
        "tool_call_id": tool_call.id,
        "content": json.dumps(result, ensure_ascii=False),
    }


##################################
#Testing
##################################

if __name__ == "__main__":
    print(f"{len(TOOLS)} tools loaded: {[t['function']['name'] for t in TOOLS]}")
    print(call_tool("get_goals", {}))
    print(call_tool("get_day_summary", {"date": "19-12-2026"}))
    print(call_tool("unknown_tool", {}))

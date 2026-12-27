import importlib.util
import json
import os

# the business service file name contains a dash, so it must be loaded via importlib
_BS_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lifttrack-business_service.py")
_bs_spec = importlib.util.spec_from_file_location("lifttrack_bs", _BS_PATH)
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

TOOLS = [
    _fn("list_facilities",
        "List all gyms/facilities.",
        {}),
    _fn("create_facility",
        "Add a new gym/facility.",
        {
            "name": {"type": "string", "description": "Name of the facility"},
            "location": {"type": "string", "description": "Location of the facility, optional"},
            "isRegular": {"type": "boolean", "description": "Whether this is the user's regular gym"},
        },
        required=["name"]),
    _fn("update_facility",
        "Update an existing gym/facility.",
        {
            "facility_id": {"type": "string", "description": "Id of the facility"},
            "name": {"type": "string", "description": "New name"},
            "location": {"type": "string", "description": "New location, optional"},
            "isRegular": {"type": "boolean", "description": "Whether this is the user's regular gym"},
        },
        required=["facility_id", "name"]),
    _fn("delete_facility",
        "Delete a gym/facility.",
        {"facility_id": {"type": "string", "description": "Id of the facility"}},
        required=["facility_id"]),
    _fn("search_exercises",
        "Search exercises by name or muscle group. An empty query returns all exercises.",
        {"query": {"type": "string", "description": "Search term matched against exercise name or target muscle group"}},
        required=["query"]),
    _fn("create_exercise",
        "Add a new exercise.",
        {
            "name": {"type": "string", "description": "Name of the exercise"},
            "target": {"type": "string", "description": "Target muscle group (chest, lats, traps, front delt, side delt, rear delt, biceps, triceps, forearms, abs, quads, hamstrings, glutes, adductors, calves, full body)"},
            "facility_id": {"type": "string", "description": "Id of the facility where it is performed, optional"},
            "weight_type": {"type": "string", "description": "plate or stack"},
            "bias": {"type": "string", "description": "Muscle length bias: unknown, lengthen, shorten or mid"},
            "brand": {"type": "string", "description": "Equipment brand of the machine (e.g. Technogym), free text, optional"},
        },
        required=["name"]),
    _fn("update_exercise",
        "Update an existing exercise.",
        {
            "exercise_id": {"type": "string", "description": "Id of the exercise"},
            "name": {"type": "string", "description": "New name"},
            "target": {"type": "string", "description": "Target muscle group (chest, lats, traps, front delt, side delt, rear delt, biceps, triceps, forearms, abs, quads, hamstrings, glutes, adductors, calves, full body)"},
            "facility_id": {"type": "string", "description": "Facility id, optional"},
            "weight_type": {"type": "string", "description": "plate or stack"},
            "bias": {"type": "string", "description": "unknown, lengthen, shorten or mid"},
            "brand": {"type": "string", "description": "Equipment brand of the machine, free text, optional"},
        },
        required=["exercise_id", "name"]),
    _fn("delete_exercise",
        "Delete an exercise.",
        {"exercise_id": {"type": "string", "description": "Id of the exercise"}},
        required=["exercise_id"]),
    _fn("log_set",
        f"Log a workout set for a day.",
        {
            "date": {"type": "string", "description": _DATE_HELP},
            "exercise_id": {"type": "string", "description": "Id of the exercise performed"},
            "weight": {"type": "number", "description": "Weight in kg"},
            "reps": {"type": "integer", "description": "Number of reps"},
            "rir": {"type": "integer", "description": "Reps in reserve from 0 to 10 (0 = failure), optional"},
        },
        required=["date", "exercise_id", "weight", "reps"]),
    _fn("remove_set",
        "Remove a logged set from a day's workout.",
        {
            "date": {"type": "string", "description": _DATE_HELP},
            "set_id": {"type": "string", "description": "Id of the set to remove"},
        },
        required=["date", "set_id"]),
    _fn("get_workout",
        "Get the name and all logged sets of a day's workout.",
        {"date": {"type": "string", "description": _DATE_HELP}},
        required=["date"]),
    _fn("get_workout_summary",
        "Get the workout summary of a day: name, number of sets, total volume and per-exercise breakdown.",
        {"date": {"type": "string", "description": _DATE_HELP}},
        required=["date"]),
    _fn("list_tracked_workout_days",
        "List all dates that have workout data, sorted chronologically.",
        {}),
    _fn("get_personal_records",
        "Get the personal records of every exercise: the best volume set (highest weight x reps) "
        "and the heaviest weight lifted, each with its date and reps in reserve (RIR). "
        "A set with the same weight and reps but a higher RIR replaces the record.",
        {}),
    _fn("get_lift_goals",
        "Get the training goals: the target number of sets per cycle for each muscle group "
        "(0 = no goal for that muscle).",
        {}),
    _fn("update_lift_goals",
        "Update the training goals: the target number of sets per cycle for each muscle group. "
        "Only the muscle groups provided are changed, the others keep their current target. "
        "Use 0 to remove a goal.",
        {
            "goals": {
                "type": "object",
                "description": "Muscle group -> target sets per cycle, e.g. {\"chest\": 12, \"quads\": 16}. "
                               "Muscle groups: chest, lats, traps, front delt, side delt, rear delt, biceps, "
                               "triceps, forearms, abs, quads, hamstrings, glutes, adductors, calves, full body",
            },
        },
        required=["goals"]),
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

def _facility_or_error(facility_id: str):
    target = bs.get_facility(facility_id)
    if target is None:
        raise ValueError(f"facility {facility_id} not found")
    return target

def _exercise_or_error(exercise_id: str):
    target = bs.get_exercise(exercise_id)
    if target is None:
        raise ValueError(f"exercise {exercise_id} not found")
    return target

def _handle_list_facilities(args):
    return {"facilities": [bs.facility(**d).model_dump() for d in bs.load_facilities().values()]}

def _handle_create_facility(args):
    return {"facility": _dump(bs.save_facility(
        name=str(args["name"]),
        location=str(args.get("location", "")),
        isRegular=bool(args.get("isRegular", False)),
    ))}

def _handle_update_facility(args):
    updated = bs.update_facility(
        facility_id=str(args["facility_id"]),
        name=str(args["name"]),
        location=str(args.get("location", "")),
        isRegular=bool(args.get("isRegular", False)),
    )
    if updated is None:
        raise ValueError(f"facility {args['facility_id']} not found")
    return {"facility": _dump(updated)}

def _handle_delete_facility(args):
    return {"deleted": bs.delete_facility(str(args["facility_id"]))}

def _handle_search_exercises(args):
    query = str(args.get("query", "")).strip()
    exercises = bs.find_exercises(query) if query else [bs.exercise(**d) for d in bs.load_exercises().values()]
    return {"exercises": _dump(exercises)}

def _handle_create_exercise(args):
    return {"exercise": _dump(bs.save_exercise(
        name=str(args["name"]),
        target=str(args.get("target", "")),
        facility_id=str(args.get("facility_id", "")),
        weight_type=str(args.get("weight_type", "plate")),
        bias=str(args.get("bias", "unknown")),
        brand=str(args.get("brand", "")),
    ))}

def _handle_update_exercise(args):
    updated = bs.update_exercise(
        exercise_id=str(args["exercise_id"]),
        name=str(args["name"]),
        target=str(args.get("target", "")),
        facility_id=str(args.get("facility_id", "")),
        weight_type=str(args.get("weight_type", "plate")),
        bias=str(args.get("bias", "unknown")),
        brand=str(args.get("brand", "")),
    )
    if updated is None:
        raise ValueError(f"exercise {args['exercise_id']} not found")
    return {"exercise": _dump(updated)}

def _handle_delete_exercise(args):
    return {"deleted": bs.delete_exercise(str(args["exercise_id"]))}

def _handle_log_set(args):
    _exercise_or_error(str(args["exercise_id"]))
    return {"set": _dump(bs.add_set(
        date=str(args["date"]),
        exercise_id=str(args["exercise_id"]),
        weight=float(args["weight"]),
        reps=int(args["reps"]),
        rir=int(args.get("rir", 0)),
    ))}

def _handle_remove_set(args):
    return {"removed": bs.remove_set(str(args["date"]), str(args["set_id"]))}

def _handle_get_workout(args):
    date = str(args["date"])
    return {"date": date, "name": bs.load_workout_name(date),
            "sets": _dump(bs.load_workout(date))}

def _handle_get_workout_summary(args):
    return _dump(bs.get_day_summary(str(args["date"])))

def _handle_list_tracked_workout_days(args):
    return {"days": bs.list_tracked_days()}

def _handle_get_personal_records(args):
    return {"prs": _dump(bs.get_personal_records())}

def _handle_get_lift_goals(args):
    return {"goals": bs.load_lift_goals()}

def _handle_update_lift_goals(args):
    current = bs.load_lift_goals()
    current.update({str(g): int(v) for g, v in args["goals"].items()})
    return {"goals": bs.save_lift_goals(current)}

_HANDLERS = {
    "list_facilities": _handle_list_facilities,
    "create_facility": _handle_create_facility,
    "update_facility": _handle_update_facility,
    "delete_facility": _handle_delete_facility,
    "search_exercises": _handle_search_exercises,
    "create_exercise": _handle_create_exercise,
    "update_exercise": _handle_update_exercise,
    "delete_exercise": _handle_delete_exercise,
    "log_set": _handle_log_set,
    "remove_set": _handle_remove_set,
    "get_workout": _handle_get_workout,
    "get_workout_summary": _handle_get_workout_summary,
    "list_tracked_workout_days": _handle_list_tracked_workout_days,
    "get_personal_records": _handle_get_personal_records,
    "get_lift_goals": _handle_get_lift_goals,
    "update_lift_goals": _handle_update_lift_goals,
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
    print(call_tool("get_workout_summary", {"date": "19-12-2026"}))

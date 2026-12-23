import importlib.util
import json
import os
from datetime import date

# the Google Health connector is loaded via importlib like the other feature modules
_GH_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ghealth.py")
_gh_spec = importlib.util.spec_from_file_location("ghealth", _GH_PATH)
ghealth = importlib.util.module_from_spec(_gh_spec)
_gh_spec.loader.exec_module(ghealth)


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
    _fn("get_fit_day",
        "Get the Google Health data stored locally for a day: steps, calories, heart rate, "
        "sleep, weight, floors and exercises. Returns synced:false if the day was never synced.",
        {"date": {"type": "string", "description": _DATE_HELP}},
        required=["date"]),
    _fn("refresh_fit_day",
        "Hard refresh: fetch the day's data from Google Health now (API calls to the "
        "user's bracelet data) and update the local copy.",
        {"date": {"type": "string", "description": _DATE_HELP}},
        required=["date"]),
    _fn("list_tracked_fit_days",
        "List all dates that have synced Google Health data, sorted chronologically.",
        {}),
]


##################################
#Tool execution
##################################

def _parse_date(date_str: str) -> date:
    d, m, y = str(date_str).split("-")
    return date(int(y), int(m), int(d))

def _handle_get_fit_day(args):
    day = _parse_date(args["date"])
    data = ghealth.load_day(day)
    if data is None:
        return {"synced": False, "date": day.isoformat()}
    return {"synced": True, "day": data}

def _handle_refresh_fit_day(args):
    return {"synced": True, "day": ghealth.refresh_day(_parse_date(args["date"]))}

def _handle_list_tracked_fit_days(args):
    return {"days": ghealth.list_tracked_days()}

_HANDLERS = {
    "get_fit_day": _handle_get_fit_day,
    "refresh_fit_day": _handle_refresh_fit_day,
    "list_tracked_fit_days": _handle_list_tracked_fit_days,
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
    print(call_tool("list_tracked_fit_days", {}))

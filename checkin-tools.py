"""Tools d'action du Long-Term Coach (check-in).

Le snapshot initial est injecté dans le prompt du coach : ces tools ne servent
qu'aux actions (mise à jour de la roadmap, sauvegarde du check-in au journal),
pas à la récupération des données d'analyse.
"""

import json

import checkin as ci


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

_DATE_HELP = "Day in dd-mm-yyyy format (e.g. 26-12-2026)"

TOOLS = [
    _fn("update_roadmap",
        "Update the user's goal structure in goals.json: long_term_goals (the roadmap), "
        "macro_goals (mid-term cycle goals) and micro_goals (weekly actionable goals). "
        "Derive the structure from the user's primary goal. Only the provided lists are "
        "replaced, the others are kept.",
        {
            "long_term_goals": {"type": "array", "items": {"type": "string"},
                               "description": "Long-term goals (the roadmap, free text)"},
            "macro_goals": {"type": "array", "items": {"type": "string"},
                            "description": "Macro-cycle goals (free text)"},
            "micro_goals": {"type": "array", "items": {"type": "string"},
                            "description": "Short-term / weekly goals (free text)"},
        }),
    _fn("save_checkin",
        "Save the check-in to the journal: objectives, description, user answers and "
        "strategy decisions. Call it once the check-in discussion is complete.",
        {
            "date": {"type": "string", "description": _DATE_HELP},
            "macro_objectives": {"type": "array", "items": {"type": "string"},
                                 "description": "Macro objectives set for the next period"},
            "micro_objectives": {"type": "array", "items": {"type": "string"},
                                 "description": "Micro objectives set for the next period"},
            "description": {"type": "string",
                            "description": "Short summary of the period analysed"},
            "answers": {"type": "array", "items": {"type": "string"},
                        "description": "User answers as 'question -> answer' strings"},
            "decisions": {"type": "string",
                          "description": "Decisions and strategy changes for the next period"},
        },
        required=["date", "macro_objectives", "micro_objectives", "description", "answers", "decisions"]),
]


##################################
#Tool execution
##################################

def _handle_update_roadmap(args):
    return {"roadmap": ci.update_roadmap(
        long_term_goals=args.get("long_term_goals"),
        macro_goals=args.get("macro_goals"),
        micro_goals=args.get("micro_goals"),
    )}

def _handle_save_checkin(args):
    entry = ci.save_checkin({
        "date": str(args["date"]),
        "macro_objectives": [str(o) for o in args.get("macro_objectives", [])],
        "micro_objectives": [str(o) for o in args.get("micro_objectives", [])],
        "description": str(args.get("description", "")),
        "answers": [str(a) for a in args.get("answers", [])],
        "decisions": str(args.get("decisions", "")),
    })
    return {"saved": True, "date": entry["date"], "id": entry["id"]}

_HANDLERS = {
    "update_roadmap": _handle_update_roadmap,
    "save_checkin": _handle_save_checkin,
}

def knows_tool(name: str) -> bool:
    return name in _HANDLERS

def call_tool(name: str, arguments: dict) -> dict:
    handler = _HANDLERS.get(name)
    if handler is None:
        return {"error": f"unknown tool: {name}"}
    try:
        return handler(arguments or {})
    except Exception as e:
        return {"error": str(e)}

def execute_tool_call(tool_call) -> dict:
    """Execute an OpenAI tool_call object and return the matching
    {"role": "tool", ...} message."""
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
    print(call_tool("update_roadmap", {"micro_goals": ["3 séances cette semaine"]}))

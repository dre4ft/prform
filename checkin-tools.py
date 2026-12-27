"""Tools d'action du Long-Term Coach (check-in).

Le snapshot initial est injecté dans le prompt du coach : ces tools ne servent
qu'aux actions (mise à jour de la roadmap, sauvegarde du check-in au journal),
pas à la récupération des données d'analyse.
"""

import json

import checkin as ci
import coaching

# définition du dernier formulaire généré par l'agent (transmise au frontend)
_pending_form = None

FORM_QUESTION_TYPES = ["multiple_choice", "text_input", "multi_select",
                       "numeric", "rating", "yes_no", "date"]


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
    _fn("create_checkin_form",
        "Generate an interactive form displayed in the UI. The user fills it and "
        "the structured answers are sent back to you. Use it to collect missing "
        "information instead of asking questions in plain conversation. You may "
        "call it several times, one short form at a time.",
        {
            "form_id": {"type": "string", "description": "Unique form id, e.g. initial_assessment_001"},
            "title": {"type": "string", "description": "Title shown at the top of the form"},
            "description": {"type": "string", "description": "Short intro text of the form"},
            "questions": {
                "type": "array",
                "description": "Questions of the form",
                "items": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "string", "description": "Unique question id"},
                        "question": {"type": "string", "description": "Question text"},
                        "type": {"type": "string",
                                 "description": "multiple_choice, text_input, multi_select, numeric, rating, yes_no or date"},
                        "options": {"type": "array", "items": {"type": "string"},
                                    "description": "Choices for multiple_choice / multi_select / rating (rating: ordered labels)"},
                        "placeholder": {"type": "string", "description": "Placeholder for text_input"},
                        "required": {"type": "boolean", "description": "Whether an answer is mandatory"},
                    },
                    "required": ["id", "question", "type"],
                    "additionalProperties": False,
                },
            },
        },
        required=["form_id", "title", "questions"]),
    _fn("activate_roadmap",
        "Persist and activate the coaching roadmap AFTER the user has explicitly "
        "validated it. Archives any previous active cycle (history is kept).",
        {
            "long_term_goal": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "description": {"type": "string"},
                    "target_date": {"type": "string", "description": "dd-mm-yyyy or empty"},
                },
                "required": ["title"],
            },
            "strategy": {"type": "string", "description": "General strategy summary"},
            "phase": {"type": "string", "description": "off-season, improvement, contest-prep or post-show"},
            "macro_goals": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "title": {"type": "string"},
                        "description": {"type": "string"},
                        "due_date": {"type": "string"},
                        "priority": {"type": "integer"},
                    },
                    "required": ["title"],
                },
            },
            "micro_goals": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "parent_title": {"type": "string", "description": "Title of the parent macro goal"},
                        "title": {"type": "string"},
                        "description": {"type": "string"},
                        "due_date": {"type": "string"},
                        "priority": {"type": "integer"},
                    },
                    "required": ["title"],
                },
            },
        },
        required=["long_term_goal", "strategy", "macro_goals", "micro_goals"]),
    _fn("update_roadmap",
        "Light update of the ACTIVE coaching cycle: replace the long-term goal title, "
        "the macro goals or the micro goals titles (existing statuses and ids are kept "
        "when possible). Only the provided lists are replaced. Use activate_roadmap for "
        "the initial validated roadmap instead.",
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

def _validate_form(form: dict) -> str | None:
    """Valide la définition déclarative : types autorisés uniquement."""
    if not form.get("form_id") or not form.get("title"):
        return "form_id and title are required"
    questions = form.get("questions") or []
    if not questions:
        return "at least one question is required"
    for q in questions:
        if q.get("type") not in FORM_QUESTION_TYPES:
            return f"invalid question type: {q.get('type')} (allowed: {', '.join(FORM_QUESTION_TYPES)})"
        if not q.get("id") or not q.get("question"):
            return "every question needs an id and a question"
        if q.get("type") in ("multiple_choice", "multi_select", "rating") and not q.get("options"):
            return f"question {q.get('id')} needs options"
    return None

def _handle_create_checkin_form(args):
    global _pending_form
    form = {
        "form_id": str(args.get("form_id", "")),
        "title": str(args.get("title", "")),
        "description": str(args.get("description", "")),
        "questions": [
            {
                "id": str(q.get("id", "")),
                "question": str(q.get("question", "")),
                "type": str(q.get("type", "")),
                "options": [str(o) for o in (q.get("options") or [])],
                "placeholder": str(q.get("placeholder", "")),
                "required": bool(q.get("required", False)),
            }
            for q in (args.get("questions") or [])
        ],
    }
    error = _validate_form(form)
    if error:
        return {"error": error}
    _pending_form = form
    return {"form_created": True, "form_id": form["form_id"]}

def get_pending_form() -> dict | None:
    """Récupère (et consomme) la dernière définition de formulaire générée."""
    global _pending_form
    form, _pending_form = _pending_form, None
    return form

def _handle_activate_roadmap(args):
    cycle = coaching.start_cycle(
        long_term_goal=args.get("long_term_goal") or {},
        strategy=str(args.get("strategy", "")),
        phase=str(args.get("phase", "off-season")),
        macro_goals=args.get("macro_goals") or [],
        micro_goals=args.get("micro_goals") or [],
    )
    return {"activated": True, "cycle_id": cycle["id"],
            "macro_goals": len(cycle["macro_goals"]),
            "micro_goals": len(cycle["micro_goals"])}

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
    "create_checkin_form": _handle_create_checkin_form,
    "activate_roadmap": _handle_activate_roadmap,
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

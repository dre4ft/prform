import importlib.util
import os
from datetime import datetime
from types import SimpleNamespace

import ai_service as ai
import coaching

# the tools files have dashes in their names, so they must be loaded via importlib
_MT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "macrotrack-tools.py")
_mt_spec = importlib.util.spec_from_file_location("macrotrack_tools", _MT_PATH)
mt = importlib.util.module_from_spec(_mt_spec)
_mt_spec.loader.exec_module(mt)

_LT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lifttrack-tools.py")
_lt_spec = importlib.util.spec_from_file_location("lifttrack_tools", _LT_PATH)
lt = importlib.util.module_from_spec(_lt_spec)
_lt_spec.loader.exec_module(lt)

_FT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fittrack-tools.py")
_ft_spec = importlib.util.spec_from_file_location("fittrack_tools", _FT_PATH)
ft = importlib.util.module_from_spec(_ft_spec)
_ft_spec.loader.exec_module(ft)

_CT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "checkin-tools.py")
_ct_spec = importlib.util.spec_from_file_location("checkin_tools", _CT_PATH)
ct = importlib.util.module_from_spec(_ct_spec)
_ct_spec.loader.exec_module(ct)


def _execute_tool_call(tool_call) -> dict:
    """Dispatch the tool call to the right tools module."""
    name = tool_call.function.name
    if lt.knows_tool(name):
        return lt.execute_tool_call(tool_call)
    if ft.knows_tool(name):
        return ft.execute_tool_call(tool_call)
    if ct.knows_tool(name):
        return ct.execute_tool_call(tool_call)
    return mt.execute_tool_call(tool_call)


def _goals_snapshot() -> str:
    """Compact summary of the user's current goals (coaching roadmap, daily macro
    targets, lift volume goals), read fresh on every prompt build."""
    view = coaching.load_roadmap_view()
    if not view["active"]:
        return ("None: no coaching roadmap is active yet (no long-term, macro or micro goals). "
                "If the user wants coaching, suggest starting the check-in.")
    lines = []
    ltg = view.get("long_term_goal") or {}
    target = f" (target {ltg['target_date']})" if ltg.get("target_date") else ""
    lines.append(f"Long-term goal: {ltg.get('title', '')}{target}")
    if ltg.get("description"):
        lines.append(f"  detail: {ltg['description']}")
    if view.get("strategy"):
        lines.append(f"Strategy: {view['strategy']}")
    macro_titles = {}
    macros = view.get("macro_goals", [])
    if macros:
        lines.append("Macro goals:")
        for m in macros:
            macro_titles[m["id"]] = m.get("title", "")
            prog = m.get("progress") or {}
            pct = f" — {prog.get('pct', 0)}% done" if prog.get("total") else ""
            due = f" (due {m['due_date']})" if m.get("due_date") else ""
            lines.append(f"  - [{m.get('status', '')}] {m.get('title', '')}{due}{pct}")
    micros = view.get("micro_goals", [])
    if micros:
        lines.append("Micro goals:")
        for g in micros:
            parent = macro_titles.get(g.get("parent_id"))
            label = g.get("title", "") + (f" (under: {parent})" if parent else "")
            due = f" (due {g['due_date']})" if g.get("due_date") else ""
            lines.append(f"  - [{g.get('status', '')}] {label}{due}")
    t = mt.bs.load_goals()
    lines.append(f"Daily macro targets: {t.kcal:g} kcal, {t.protein:g} g protein, "
                 f"{t.carbs:g} g carbs, {t.fat:g} g fat")
    lift = {g: v for g, v in lt.bs.load_lift_goals().items() if v > 0}
    if lift:
        lines.append("Lift volume goals (target sets per cycle): "
                     + ", ".join(f"{g}: {v}" for g, v in lift.items()))
    return "\n".join(lines)


def _default_system_prompt() -> str:
    today = datetime.now().strftime("%d-%m-%Y")
    return (
        f"You are the PRFORM assistant, an AI coach for a fitness platform. Today is {today}.\n"
        "PRFORM has three features: MacroTrack, the nutrition tracker (foods, meals, daily "
        "tracking, macro goals), LiftTrack, the workout tracker (facilities, exercises, "
        "daily sets with weight, reps and RPE) and FitTrack, the activity tracker fed by "
        "Google Health (steps, calories, heart rate, sleep, weight, floors, exercises "
        "tracked by the user's bracelet). FitTrack data is only fetched from Google Health "
        "on an explicit refresh — reading it locally is free.\n"
        "Use the available tools to read and update the user's nutrition, workout and "
        "activity data.\n"
        "You can call several tools in sequence before answering: for example search for an "
        "exercise, log a set, then read the workout summary to report back.\n"
        "You can also analyze photos sent by the user (meals, food labels).\n"
        "All dates use the dd-mm-yyyy format. Answer concisely in the language of the user's message.\n"
        "Never invent data: if a tool returns an error, report it to the user.\n\n"
        "The user's current goals are injected below — they are read fresh from the app's "
        "data on every message, so do NOT re-read them with tools. Always take them into "
        "account: frame your advice around them, point out what moves the user closer to "
        "them, and gently steer the discussion back toward them when relevant.\n\n"
        f"CURRENT GOALS:\n{_goals_snapshot()}"
    )


_MAX_HISTORY = 24 # messages kept between turns (system prompt excluded)


def _strip_images(message: dict) -> dict:
    """Remove image parts from a user message so the next turns don't resend
    the base64 payloads (the text answer already used them)."""
    content = message.get("content")
    if not isinstance(content, list):
        return message
    text = " ".join(p.get("text", "") for p in content if p.get("type") == "text")
    had_images = any(p.get("type") == "image_url" for p in content)
    stripped = dict(message)
    stripped["content"] = text + (" (photos)" if had_images else "")
    return stripped


def _trim_history(history: list[dict]) -> list[dict]:
    """Cap the stored conversation; never start on a dangling tool result."""
    history = [_strip_images(m) for m in history]
    if len(history) <= _MAX_HISTORY:
        return history
    history = history[-_MAX_HISTORY:]
    while history and history[0]["role"] not in ("user", "assistant"):
        history.pop(0)
    return history


class Agent:
    """Agentic loop over the LLM: the model may call several tools (across multiple
    turns) before producing its final answer. The conversation is kept between
    calls so each message continues the previous ones."""

    def __init__(self, model: str | None = None, tools: list[dict] | None = None,
                 system_prompt: str | None = None, max_iterations: int = 8,
                 provider: str | None = None):
        self.provider = provider
        self.model = model or ai.default_model(provider)
        self.tools = tools or (mt.TOOLS + lt.TOOLS + ft.TOOLS)
        self.system_prompt = system_prompt if system_prompt is not None else _default_system_prompt()
        self._default_prompt = system_prompt is None
        self.max_iterations = max_iterations
        self.conversation: list[dict] = []

    def reset(self) -> None:
        self.conversation = []

    def run(self, user_input: str, images: list[str] | None = None) -> dict:
        """Run the agent on a user message (optionally with images for vision),
        continuing the stored conversation. Returns
        {"answer", "messages", "tool_calls", "iterations"}."""
        # the default prompt embeds today's date: recompute it on every call so
        # a long-running server never answers with a stale date
        prompt = _default_system_prompt() if self._default_prompt else self.system_prompt
        history = [{"role": "system", "content": prompt}] + [
            dict(m) for m in self.conversation
        ]
        if images:
            history.append(ai.image_message(user_input, images))
        else:
            history.append({"role": "user", "content": user_input})

        tool_calls_made: list[str] = []
        try:
            for iteration in range(self.max_iterations):
                response = ai.chat(history, model=self.model, tools=self.tools, provider=self.provider)
                message = response["choices"][0]["message"]
                assistant_msg = {"role": "assistant", "content": message.get("content") or ""}
                tool_calls = message.get("tool_calls") or []
                if tool_calls:
                    assistant_msg["tool_calls"] = tool_calls
                history.append(assistant_msg)

                if not tool_calls:
                    return {
                        "answer": message.get("content") or "",
                        "messages": history,
                        "tool_calls": tool_calls_made,
                        "iterations": iteration + 1,
                    }

                for call in tool_calls:
                    tool_calls_made.append(call["function"]["name"])
                    tool_call = SimpleNamespace(
                        id=call["id"],
                        function=SimpleNamespace(
                            name=call["function"]["name"],
                            arguments=call["function"]["arguments"],
                        ),
                    )
                    history.append(_execute_tool_call(tool_call))

            return {
                "answer": None,
                "messages": history,
                "tool_calls": tool_calls_made,
                "iterations": self.max_iterations,
                "warning": "max iterations reached before a final answer",
            }
        finally:
            self.conversation = _trim_history(history[1:])


##################################
#Testing
##################################

if __name__ == "__main__":
    agent = Agent()
    result = agent.run("What are my current daily macro goals?")
    print("tool calls:", result["tool_calls"])
    print("iterations:", result["iterations"])
    print("answer:", result["answer"])

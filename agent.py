import importlib.util
import os
from datetime import datetime
from types import SimpleNamespace

import ai_service as ai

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


def _execute_tool_call(tool_call) -> dict:
    """Dispatch the tool call to the right tools module."""
    name = tool_call.function.name
    if lt.knows_tool(name):
        return lt.execute_tool_call(tool_call)
    if ft.knows_tool(name):
        return ft.execute_tool_call(tool_call)
    return mt.execute_tool_call(tool_call)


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
        "Never invent data: if a tool returns an error, report it to the user."
    )


class Agent:
    """Agentic loop over the LLM: the model may call several tools (across multiple
    turns) before producing its final answer."""

    def __init__(self, model: str | None = None, tools: list[dict] | None = None,
                 system_prompt: str | None = None, max_iterations: int = 8,
                 provider: str | None = None):
        self.provider = provider
        self.model = model or ai.default_model(provider)
        self.tools = tools or (mt.TOOLS + lt.TOOLS + ft.TOOLS)
        self.system_prompt = system_prompt or _default_system_prompt()
        self.max_iterations = max_iterations

    def run(self, user_input: str, images: list[str] | None = None) -> dict:
        """Run the agent on a user message (optionally with images for vision).
        Returns {"answer", "messages", "tool_calls", "iterations"}."""
        messages = [{"role": "system", "content": self.system_prompt}]
        if images:
            messages.append(ai.image_message(user_input, images))
        else:
            messages.append({"role": "user", "content": user_input})

        history = [dict(m) for m in messages]
        tool_calls_made: list[str] = []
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


##################################
#Testing
##################################

if __name__ == "__main__":
    agent = Agent()
    result = agent.run("What are my current daily macro goals?")
    print("tool calls:", result["tool_calls"])
    print("iterations:", result["iterations"])
    print("answer:", result["answer"])

"""AI food description: natural language -> nutrition facts (per 100g)."""

import json
import re

import ai_service as ai

_SYSTEM = (
    "You are a nutrition estimation assistant. The user describes a food in natural "
    "language. Reply with a single JSON object containing your estimate of the "
    "nutritional values PER 100 GRAMS of that food, using these exact keys: "
    '"name" (short food name), "kcal", "fat", "protein", "carbs" (grams). '
    "Numbers only, no units, no text outside the JSON."
)

# deepseek-flash is a reasoning model: most tokens go to reasoning, so the
# budget must be large enough to leave room for the JSON answer
_MAX_TOKENS = 4000


def _extract_json(text: str) -> dict:
    text = (text or "").strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    if fence:
        text = fence.group(1).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        try:
            return json.loads(text[start:end + 1])
        except json.JSONDecodeError:
            pass
    raise RuntimeError("the AI did not return a valid JSON answer")


def _num(value, default=0.0) -> float:
    try:
        n = float(value)
    except (TypeError, ValueError):
        return default
    return round(max(0.0, n), 1)


def describe_food(description: str) -> dict:
    """Ask the AI provider to estimate the macros of a described food."""
    text = ai.chat_text(
        [
            {"role": "system", "content": _SYSTEM},
            {"role": "user", "content": description},
        ],
        temperature=0.0,
        max_tokens=_MAX_TOKENS,
    )
    data = _extract_json(text)
    return {
        "name": str(data.get("name") or "Food").strip()[:80],
        "kcal": _num(data.get("kcal")),
        "fat": _num(data.get("fat")),
        "protein": _num(data.get("protein")),
        "carbs": _num(data.get("carbs")),
    }


##################################
#Testing
##################################

if __name__ == "__main__":
    print(describe_food("Un bol de riz blanc cuit avec du poulet grillé"))

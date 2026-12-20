import base64
import importlib.util
import json
import mimetypes
import os
import ssl
import urllib.error
import urllib.request
from types import SimpleNamespace

import certifi
from dotenv import load_dotenv

_SSL_CONTEXT = ssl.create_default_context(cafile=certifi.where())

load_dotenv()  # loads .env from the project directory (existing env vars take precedence)

DEFAULT_TIMEOUT = int(os.environ.get("LMSTUDIO_TIMEOUT", "300"))

PROVIDERS = {
    "lmstudio": {
        "base_url": os.environ.get("LMSTUDIO_BASE_URL", "http://127.0.0.1:1234/v1"),
        "model": os.environ.get("LMSTUDIO_MODEL", "prism-ml/bonsai-27b"),
    },
    "deepseek": {
        "base_url": os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1"),
        "model": os.environ.get("DEEPSEEK_MODEL", "deepseek-chat"),
        "api_key": os.environ.get("DEEPSEEK_API_KEY"), # loaded from .env by load_dotenv()
    },
}
DEFAULT_PROVIDER = os.environ.get("PRFORM_AI_PROVIDER", "lmstudio")


##################################
#Providers
##################################

def get_provider(name: str | None = None) -> dict:
    """Return the config of a provider (base_url, model, api_key_env)."""
    name = name or DEFAULT_PROVIDER
    if name not in PROVIDERS:
        raise ValueError(f"unknown AI provider: {name} (available: {', '.join(PROVIDERS)})")
    return PROVIDERS[name]

def _headers(config: dict) -> dict:
    headers = {"Content-Type": "application/json"}
    if config.get("api_key"):
        headers["Authorization"] = f"Bearer {config['api_key']}"
    elif "api_key" in config:
        raise RuntimeError(
            f"API key is not set for provider {config['base_url']} — add it to .env "
            f"(see DEEPSEEK_API_KEY)")
    return headers

def default_model(provider: str | None = None) -> str:
    return get_provider(provider)["model"]


##################################
#Low-level client
##################################

def _request(method: str, path: str, payload: dict | None = None, provider: str | None = None) -> dict:
    config = get_provider(provider)
    req = urllib.request.Request(
        config["base_url"] + path,
        data=json.dumps(payload).encode("utf-8") if payload is not None else None,
        method=method,
        headers=_headers(config),
    )
    try:
        with urllib.request.urlopen(req, timeout=DEFAULT_TIMEOUT, context=_SSL_CONTEXT) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"AI provider error {e.code}: {detail}") from e

def _post(path: str, payload: dict, provider: str | None = None) -> dict:
    return _request("POST", path, payload, provider)

def list_models(provider: str | None = None) -> list[str]:
    data = _request("GET", "/models", provider=provider)
    return [m["id"] for m in data.get("data", [])]


##################################
#Vision helpers
##################################

def encode_image(image_path: str) -> str:
    """Encode an image file as a base64 data URL for vision models."""
    mime = mimetypes.guess_type(image_path)[0] or "image/png"
    with open(image_path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode("ascii")
    return f"data:{mime};base64,{b64}"

def image_message(text: str, images: list[str]) -> dict:
    """Build a user message mixing text and images (paths or data URLs)."""
    content = [{"type": "text", "text": text}]
    for image in images:
        url = image if image.startswith("data:") else encode_image(image)
        content.append({"type": "image_url", "image_url": {"url": url}})
    return {"role": "user", "content": content}


##################################
#Chat interface
##################################

def chat(messages: list[dict], model: str | None = None, temperature: float = 0.0,
         max_tokens: int | None = None, tools: list[dict] | None = None,
         provider: str | None = None) -> dict:
    """Raw chat completion call. Returns the full OpenAI-format response."""
    payload = {
        "model": model or default_model(provider),
        "messages": messages,
        "temperature": temperature,
    }
    if max_tokens:
        payload["max_tokens"] = max_tokens
    if tools:
        payload["tools"] = tools
    return _post("/chat/completions", payload, provider)

def chat_text(messages: list[dict], model: str | None = None, temperature: float = 0.0,
              max_tokens: int | None = None, provider: str | None = None) -> str:
    """Simple chat call returning the assistant text content."""
    response = chat(messages, model=model, temperature=temperature, max_tokens=max_tokens,
                    provider=provider)
    return response["choices"][0]["message"].get("content") or ""

def describe_image(images: str | list[str], prompt: str = "Describe this image.",
                   model: str | None = None, provider: str | None = None) -> str:
    """Send one or more images to the vision model and return its description."""
    if isinstance(images, str):
        images = [images]
    return chat_text([image_message(prompt, images)], model=model, provider=provider)

def chat_with_tools(messages: list[dict], tools: list[dict] | None = None,
                    model: str | None = None, max_iterations: int = 5,
                    provider: str | None = None) -> dict:
    """Agent loop: the model answers and calls tools until it produces a final answer.
    Tool calls are executed through macrotrack-tools. Returns the final content
    and the full conversation transcript."""
    tools = tools or mt.TOOLS
    history = [dict(m) for m in messages]
    for _ in range(max_iterations):
        response = chat(history, model=model, tools=tools, provider=provider)
        message = response["choices"][0]["message"]
        assistant_msg = {"role": "assistant", "content": message.get("content") or ""}
        tool_calls = message.get("tool_calls")
        if tool_calls:
            assistant_msg["tool_calls"] = tool_calls
        history.append(assistant_msg)
        if not tool_calls:
            return {"content": message.get("content"), "messages": history}
        for call in tool_calls:
            tool_call = SimpleNamespace(
                id=call["id"],
                function=SimpleNamespace(
                    name=call["function"]["name"],
                    arguments=call["function"]["arguments"],
                ),
            )
            history.append(mt.execute_tool_call(tool_call))
    return {"content": None, "messages": history}


##################################
#Testing
##################################

if __name__ == "__main__":
    print(f"default provider: {DEFAULT_PROVIDER}")
    for name, config in PROVIDERS.items():
        print(f"- {name}: {config['base_url']} (model {config['model']})")
    try:
        models = list_models()
        print(f"models on default provider: {models or 'none'}")
    except Exception as e:
        print(f"cannot reach default provider: {e}")

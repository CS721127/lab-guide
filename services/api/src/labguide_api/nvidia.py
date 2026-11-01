"""NVIDIA 托管接口；固定官方来源、无付费后备、无自动重试。"""
import json
import os
import time

from dotenv import dotenv_values
import httpx

from labguide_api.database import ROOT

DEFAULT_MODEL = "minimaxai/minimax-m3.1-flash"
ENDPOINT = "https://integrate.api.nvidia.com/v1/chat/completions"


class ModelError(RuntimeError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def model_settings():
    local = dotenv_values(ROOT / ".env", interpolate=False)
    return {"api_key": os.environ.get("NVIDIA_API_KEY", local.get("NVIDIA_API_KEY") or ""),
            "model": os.environ.get("NVIDIA_MODEL", local.get("NVIDIA_MODEL") or DEFAULT_MODEL)}


class NvidiaClient:
    def __init__(self, api_key, model, *, transport=None):
        if not api_key:
            raise ModelError("model_not_configured")
        self.api_key, self.model, self.transport = api_key, model, transport

    def complete(self, messages, *, tools=None, max_tokens=1024):
        if len(json.dumps(messages, ensure_ascii=False)) > 40000:
            raise ModelError("model_input_budget_exceeded")
        payload = {"model": self.model, "messages": messages, "stream": False,
                   "max_tokens": min(max_tokens, 2048), "temperature": 0.3}
        if tools:
            payload.update(tools=tools, tool_choice="auto")
        started = time.monotonic()
        try:
            with httpx.Client(timeout=httpx.Timeout(90, connect=10), transport=self.transport,
                              follow_redirects=False, trust_env=False) as client:
                with client.stream("POST", ENDPOINT, headers={"Authorization": f"Bearer {self.api_key}"}, json=payload) as response:
                    if response.status_code != 200:
                        code = {401: "model_authentication_failed", 403: "model_access_denied",
                                429: "model_rate_limited"}.get(response.status_code,
                                "model_unavailable" if response.status_code >= 500 else "model_request_rejected")
                        raise ModelError(code)
                    data = bytearray()
                    for chunk in response.iter_bytes():
                        data.extend(chunk)
                        if len(data) > 262144:
                            raise ModelError("model_response_too_large")
            result = json.loads(data)
            choice = result["choices"][0]
            if choice.get("finish_reason") == "length":
                raise ModelError("model_output_incomplete")
            message = choice["message"]
            content = message.get("content") or ""
            tools = message.get("tool_calls") or []
            if not isinstance(content, str) or not isinstance(tools, list) or (not content and not tools):
                raise ModelError("model_invalid_response")
            if '<think>' in content or '</think>' in content or len(tools) > 3:
                raise ModelError("model_invalid_response")
            visible_tools = [{"id": item["id"], "type": "function", "function": {
                "name": item["function"]["name"], "arguments": item["function"]["arguments"],
            }} for item in tools]
            usage = result.get("usage", {})
            usage = {key:value for key,value in usage.items()
                     if key in ("prompt_tokens", "completion_tokens", "total_tokens") and type(value) is int}
            return {"content": content, "tool_calls": visible_tools, "model": result.get("model", self.model),
                    "usage": usage, "duration_ms": round((time.monotonic()-started)*1000)}
        except httpx.TimeoutException:
            raise ModelError("model_timeout") from None
        except httpx.HTTPError:
            raise ModelError("model_unavailable") from None
        except (ValueError, KeyError, IndexError, TypeError):
            raise ModelError("model_invalid_response") from None

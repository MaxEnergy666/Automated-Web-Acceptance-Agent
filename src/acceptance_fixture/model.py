"""Bounded Chat Completions transport for a configured tool-calling model."""

import asyncio
import json
import os
import re
import stat
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from .config import state_dir

MODEL_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_./:@-]{0,127}")
TOOL_ID = re.compile(r"[A-Za-z0-9_-]{1,128}")
TOKEN_FIELDS = ("prompt_tokens", "completion_tokens", "total_tokens", "prompt_cache_hit_tokens", "prompt_cache_miss_tokens")
MAX_RESPONSE_BYTES = 128 * 1024
MAX_OUTPUT_TOKENS = 384
# DeepSeek's published peak CNY rates per million tokens, checked 2026-11-25.
FLASH_INPUT_PEAK = Decimal(2)
FLASH_CACHED_PEAK = Decimal("0.04")
FLASH_OUTPUT_PEAK = Decimal(8)
FLASH_CONTEXT_CEILING = 1_100_000  # Conservative upper bound for the documented 1M context.
PRICING_DATE = "2026-11-25"


class ModelConfigError(ValueError):
    pass


class ModelFailure(RuntimeError):
    """A short diagnostic code safe for the operator's report."""

    def __init__(self, code, status=None):
        super().__init__(code)
        self.status = status


def model_endpoint(base_url):
    try:
        parts = urlsplit(base_url.strip())
        port = parts.port
    except ValueError:
        raise ModelConfigError("模型地址格式错误") from None
    local = parts.hostname in ("localhost", "127.0.0.1", "::1")
    if (not parts.hostname or parts.username is not None or parts.password is not None
        or parts.query or parts.fragment or port == 0
        or not (parts.scheme == "https" or (parts.scheme == "http" and local))):
        raise ModelConfigError("模型地址须为 HTTPS 或本机 HTTP，且只含服务地址和路径")
    address = parts.geturl().rstrip("/")
    return address if address.endswith("/chat/completions") else address + "/chat/completions"


def private_key_file(path):
    try:
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise ModelConfigError("模型密钥文件须由当前用户持有，权限为 600")
        with path.open(encoding="utf-8") as stream:
            return stream.read(4097).strip()
    except FileNotFoundError:
        return ""
    except (OSError, UnicodeError):
        raise ModelConfigError("无法读取模型密钥文件") from None


def configured_model():
    path = state_dir() / "model_config.json"
    try:
        with path.open(encoding="utf-8") as stream:
            values = json.loads(stream.read(4096))
        if not isinstance(values, dict) or any(not isinstance(v, str) for v in values.values()):
            raise ValueError("Invalid stored settings")
        return values
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        raise ModelConfigError("本机模型配置无法读取") from None


def official_deepseek(endpoint):
    parts = urlsplit(endpoint)
    return parts.scheme == "https" and parts.hostname == "api.deepseek.com" and parts.port in (None, 443)


@dataclass(frozen=True)
class ModelConfig:
    model: str
    endpoint: str = field(repr=False)
    api_key: str = field(repr=False)
    disable_thinking: bool = False
    max_call_cny: Decimal | None = None

    @classmethod
    def from_environment(cls):
        local = configured_model()
        base_url = os.getenv("ACCEPTANCE_MODEL_BASE_URL") or os.getenv("DASHSCOPE_BASE_URL") or local.get("base_url")
        model = os.getenv("ACCEPTANCE_MODEL_ID") or local.get("model")
        if not base_url or not model:
            raise ModelConfigError("请设置 ACCEPTANCE_MODEL_BASE_URL 和 ACCEPTANCE_MODEL_ID")
        if not MODEL_ID.fullmatch(model):
            raise ModelConfigError("模型名称格式错误")
        endpoint = model_endpoint(base_url)
        hostname = urlsplit(endpoint).hostname
        dashscope = hostname.endswith((".aliyuncs.com", ".alibabacloud.com"))
        key = os.getenv("ACCEPTANCE_MODEL_API_KEY")
        if not key and dashscope:
            key = os.getenv("DASHSCOPE_API_KEY")
        if not key:
            configured = os.getenv("ACCEPTANCE_MODEL_KEY_FILE")
            if not configured and local.get("base_url") and endpoint != model_endpoint(local["base_url"]):
                raise ModelConfigError("模型地址已变化，请为新地址指定对应的密钥")
            path = Path(configured).expanduser() if configured else state_dir() / "model_api_key"
            key = private_key_file(path)
        if not re.fullmatch(r"[!-~]{1,4096}", key):
            raise ModelConfigError("请配置 API Key 或权限为 600 的本机密钥文件")
        limit = None
        if official_deepseek(endpoint) and local.get("max_call_cny") is not None:
            try:
                limit = Decimal(local["max_call_cny"])
                if not limit.is_finite() or limit <= 0:
                    raise InvalidOperation()
            except InvalidOperation:
                raise ModelConfigError("单次费用上限须为正数") from None
        return cls(model, endpoint, key, disable_thinking=dashscope and model.lower().startswith("qwen"),
                   max_call_cny=limit)

    @property
    def source(self):
        return "loopback" if urlsplit(self.endpoint).hostname in ("localhost", "127.0.0.1", "::1") else "remote"

    @property
    def peak_cost_ceiling(self):
        if self.model != "deepseek-flash" or not official_deepseek(self.endpoint):
            return None
        return (FLASH_CONTEXT_CEILING * FLASH_INPUT_PEAK + MAX_OUTPUT_TOKENS * FLASH_OUTPUT_PEAK) / 1_000_000

    def peak_cost(self, usage):
        if self.peak_cost_ceiling is None or not {"prompt_tokens", "completion_tokens"} <= usage.keys():
            return None
        prompt = usage["prompt_tokens"]
        cached = usage.get("prompt_cache_hit_tokens", 0)
        if not 0 <= cached <= prompt or usage.get("prompt_cache_miss_tokens", prompt - cached) != prompt - cached:
            cached = 0
        return (cached * FLASH_CACHED_PEAK + (prompt - cached) * FLASH_INPUT_PEAK
                + usage["completion_tokens"] * FLASH_OUTPUT_PEAK) / 1_000_000


@dataclass(frozen=True)
class ToolCall:
    name: str
    arguments: str = field(repr=False)
    call_id: str


@dataclass(frozen=True)
class Reply:
    model: str | None
    usage: dict
    call: ToolCall | None = field(default=None, repr=False)
    error: str | None = None


def parse_reply(payload):
    if not isinstance(payload, dict):
        raise ModelFailure("model_protocol_error")
    model = payload.get("model")
    model = model if isinstance(model, str) and MODEL_ID.fullmatch(model) else None
    reported = payload.get("usage")
    usage = {key: reported[key] for key in TOKEN_FIELDS
             if isinstance(reported, dict) and type(reported.get(key)) is int and reported[key] >= 0}
    try:
        choices = payload["choices"]
        if len(choices) != 1:
            return Reply(model, usage, error="model_protocol_error")
        calls = choices[0]["message"].get("tool_calls") or []
        if not calls:
            return Reply(model, usage, error="model_no_tool")
        if len(calls) != 1:
            return Reply(model, usage, error="multiple_tool_calls")
        call = calls[0]
        name, arguments = call["function"]["name"], call["function"]["arguments"]
        if (call.get("type") != "function" or not TOOL_ID.fullmatch(call["id"])
            or not TOOL_ID.fullmatch(name) or not isinstance(arguments, str) or len(arguments) > 2048):
            return Reply(model, usage, error="invalid_tool_arguments")
        return Reply(model, usage, ToolCall(name, arguments, call["id"]))
    except (KeyError, TypeError, AttributeError):
        return Reply(model, usage, error="model_protocol_error")


class ChatModel:
    def __init__(self, config: ModelConfig):
        self.config = config

    async def complete(self, messages, tools, seconds):
        ceiling = self.config.peak_cost_ceiling
        limit = self.config.max_call_cny
        if limit is not None and (ceiling is None or ceiling > limit):
            raise ModelFailure("model_cost_limit")
        payload = {"model": self.config.model, "messages": messages, "tools": tools,
                   "tool_choice": "auto", "parallel_tool_calls": False, "stream": False,
                   "max_tokens": MAX_OUTPUT_TOKENS, "temperature": 0}
        if official_deepseek(self.config.endpoint):
            payload["thinking"] = {"type": "disabled"}
            payload["tool_choice"] = "required"
            if len(tools) == 1:
                payload["tool_choice"] = {"type": "function", "function": {"name": tools[0]["function"]["name"]}}
            del payload["parallel_tool_calls"]
        if self.config.disable_thinking:
            payload["enable_thinking"] = False
        headers = {"Authorization": f"Bearer {self.config.api_key}"}
        try:
            async with (
                asyncio.timeout(seconds),
                httpx.AsyncClient(follow_redirects=False) as client,
                client.stream("POST", self.config.endpoint, json=payload, timeout=seconds, headers=headers) as response,
            ):
                if response.status_code != 200:
                    failures = {401: "model_auth_error", 403: "model_auth_error", 429: "model_rate_limited"}
                    raise ModelFailure(failures.get(response.status_code, "model_http_error"), response.status_code)
                data = bytearray()
                async for part in response.aiter_bytes():
                    data.extend(part)
                    if len(data) > MAX_RESPONSE_BYTES:
                        raise ModelFailure("model_protocol_error")
                return parse_reply(json.loads(data))
        except (TimeoutError, httpx.TimeoutException):
            raise ModelFailure("model_timeout") from None
        except httpx.HTTPError:
            raise ModelFailure("model_connection_error") from None
        except (ValueError, RecursionError):
            raise ModelFailure("model_protocol_error") from None

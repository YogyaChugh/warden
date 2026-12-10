"""The only door to a language model. Every paid-call guard lives here."""
import asyncio
import json
import re
import time
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Protocol

from pydantic import BaseModel, ValidationError

from app.config import file_config, settings
from app.warden.pricing import UnknownPrice, cost


class ModelRefused(Exception):
    """A guard said no: the model is not free, or the spend cap is reached."""


class ModelLimit(Exception):
    """The provider's own usage limit. Retrying soon will not help."""


@dataclass(frozen=True)
class Reply[T: BaseModel]:
    value: T
    model: str
    tokens_in: int      # all input, cached or not
    tokens_out: int
    cache_read: int
    cache_write: int
    latency_ms: int
    list_usd: float
    cached_usd: float


@dataclass(frozen=True)
class Raw:
    text: str
    tokens_in: int
    tokens_out: int
    cache_read: int = 0
    cache_write: int = 0


class Backend(Protocol):
    async def complete(self, system: str, messages: list[dict[str, str]], schema: type[BaseModel]) -> Raw: ...


class OpenAICompatible:
    def __init__(self, model: str) -> None:
        from langchain.chat_models import init_chat_model

        s = settings()
        provider, name = model.split(":", 1)
        extra = {"base_url": s.openai_base_url, "api_key": s.openai_api_key} if provider == "openai" else {}
        self._chat = init_chat_model(name, model_provider=provider, max_retries=0, timeout=120,
                                     max_tokens=4000, **extra)

    async def complete(self, system: str, messages: list[dict[str, str]], schema: type[BaseModel]) -> Raw:
        for attempt in range(5):
            try:
                r = await self._chat.ainvoke([{"role": "system", "content": system}, *messages])
                break
            except Exception as e:
                status = getattr(e, "status_code", None)
                if "UsageLimit" in str(e):
                    raise ModelLimit(str(e)[:300]) from e
                if attempt == 4 or status not in (408, 409, 429, 500, 502, 503, 504, None):
                    raise
                await asyncio.sleep(2 ** (attempt + 1))
        u: dict[str, Any] = dict(r.usage_metadata or {})
        if not u.get("input_tokens"):
            raise RuntimeError("the provider returned no token counts, so budgets cannot be enforced")
        d = u.get("input_token_details") or {}
        return Raw(r.text if isinstance(r.text, str) else r.text(), u["input_tokens"], u["output_tokens"],
                   d.get("cache_read", 0) or 0, d.get("cache_creation", 0) or 0)


class Spend:
    """Counts billed dollars today; refuses the next call once the cap is reached."""

    def __init__(self) -> None:
        self.day, self.usd = time.strftime("%F"), 0.0

    def check(self, model: str) -> None:
        price = file_config()["price_table"].get(model)
        if price is None:
            raise UnknownPrice(f"no price for {model!r} in config/warden.yaml")
        if price.get("free"):
            return
        s = settings()
        if s.free_models_only:
            raise ModelRefused(f"{model} is not free, and FREE_MODELS_ONLY is on")
        if s.daily_spend_cap_usd is None:
            raise ModelRefused("set DAILY_SPEND_CAP_USD before using a paid model")
        if self.day != time.strftime("%F"):
            self.day, self.usd = time.strftime("%F"), 0.0
        if self.usd >= s.daily_spend_cap_usd:
            raise ModelRefused(f"today's spend cap of ${s.daily_spend_cap_usd} is reached")

    def add(self, model: str, usd: float) -> None:
        if not file_config()["price_table"][model].get("free"):
            self.usd += usd


spend = Spend()


@lru_cache
def backend(model: str) -> Backend:
    if model.startswith("fake:"):
        from app.fixtures.fake_model import FakeModel

        return FakeModel(loops=model == "fake:loop")
    if model.startswith("opencode:"):
        from app.opencode import OpenCode

        return OpenCode(model)
    return OpenAICompatible(model)


@lru_cache
def _gate() -> asyncio.Semaphore:
    return asyncio.Semaphore(settings().llm_concurrency)


def parse[T: BaseModel](text: str, schema: type[T]) -> T:
    """Pull the JSON object out of a reply that may be wrapped in prose or a code fence."""
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("no JSON object in the reply")
    return schema.model_validate(json.loads(text[start:end + 1]))


def shape(schema: type[BaseModel]) -> str:
    """sort_keys keeps the prompt prefix byte-identical, so provider caches can hit."""
    return json.dumps(schema.model_json_schema(), sort_keys=True)


async def ask[T: BaseModel](model: str, system: str, messages: list[dict[str, str]], schema: type[T]) -> Reply[T]:
    """One structured call. A malformed answer gets one retry, and both calls are counted."""
    system = f"{system}\n\nReply with one JSON object only, matching this JSON schema:\n{shape(schema)}"
    table = file_config()["price_table"]
    tin = tout = cr = cw = 0
    began = time.monotonic()
    msgs = list(messages)
    for attempt in range(2):
        spend.check(model)
        async with _gate():
            raw = await backend(model).complete(system, msgs, schema)
        tin, tout = tin + raw.tokens_in, tout + raw.tokens_out
        cr, cw = cr + raw.cache_read, cw + raw.cache_write
        one = cost(table, model, input_tokens=max(0, raw.tokens_in - raw.cache_read - raw.cache_write),
                   output_tokens=raw.tokens_out, cache_read_tokens=raw.cache_read, cache_write_tokens=raw.cache_write)
        spend.add(model, one.cached_usd)
        try:
            value = parse(raw.text, schema)
            break
        except (ValueError, ValidationError) as e:
            if attempt:
                raise
            msgs = [*msgs, {"role": "assistant", "content": raw.text or "(empty)"},
                    {"role": "user", "content": f"That was not valid: {str(e)[:300]}. Send only the JSON object."}]
    c = cost(table, model, input_tokens=max(0, tin - cr - cw), output_tokens=tout, cache_read_tokens=cr,
             cache_write_tokens=cw)
    return Reply(value, model, tin, tout, cr, cw, int((time.monotonic() - began) * 1000), c.list_usd, c.cached_usd)

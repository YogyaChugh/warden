"""Turns token counts into dollars. Prices live only in config/warden.yaml."""
from dataclasses import dataclass
from typing import Any


class UnknownPrice(KeyError):
    """A model with no price must fail loudly, or the cost results would be silently wrong."""


@dataclass(frozen=True)
class Cost:
    list_usd: float    # as if nothing had been cached
    cached_usd: float  # what is actually billed


def cost(
    table: dict[str, dict[str, float]],
    model: str,
    *,
    input_tokens: int,
    output_tokens: int,
    cache_read_tokens: int = 0,
    cache_write_tokens: int = 0,
    write_ttl: str = "5m",
    batch: bool = False,
) -> Cost:
    """input_tokens is the uncached part only, which is how Anthropic reports it."""
    if model not in table:
        raise UnknownPrice(f"no price for {model!r} in config/warden.yaml")
    p: dict[str, Any] = table[model]
    off = p["batch"] if batch else 1.0
    out = output_tokens * p["output"]
    all_input = input_tokens + cache_read_tokens + cache_write_tokens
    billed_input = (
        input_tokens
        + cache_read_tokens * p["cache_read"]
        + cache_write_tokens * p[f"cache_write_{write_ttl}"]
    )
    return Cost((all_input * p["input"] + out) * off / 1e6, (billed_input * p["input"] + out) * off / 1e6)

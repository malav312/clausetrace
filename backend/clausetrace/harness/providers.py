"""Model providers for the harness. One attempt per request: no automatic retries of paid calls.

`complete()` never raises for provider failures; it returns a Completion with `error` set so the
run records the failure as an outcome instead of silently dropping the case.
"""
from dataclasses import asdict, dataclass, field
import json
from pathlib import Path
import time

import httpx

from clausetrace.ai_review import local_env

# USD per million tokens (input, cached input, output). Dated; verify before quoting costs.
PRICING_DATE = "2026-11-18"
PRICES = {
    "gpt-5.4-mini-2026-03-17": (0.75, 0.075, 4.5),
    "claude-opus-5-5": (4.0, 0.20, 20.0),
    "claude-sonnet-5-5": (2.0, 0.10, 10.0),
    "claude-haiku-5-5": (0.10, 0.01, 0.50),
}
MAX_OUTPUT_TOKENS = 16000


@dataclass
class Completion:
    output: dict | None
    error: str | None
    model: str
    latency_ms: int
    usage: dict = field(default_factory=dict)
    cost_usd: float | None = None
    stop_reason: str | None = None
    cached: bool = False


def cost(model, input_tokens, output_tokens, cached_tokens=0):
    price = PRICES.get(model)
    if not price or input_tokens is None or output_tokens is None:
        return None
    i, c, o = price
    return round(((input_tokens - cached_tokens) * i + cached_tokens * c + output_tokens * o) / 1_000_000, 8)


def max_cost(model, request, max_tokens=MAX_OUTPUT_TOKENS):
    """Conservative preflight bound: ~1 token per 3 bytes of input plus the full output cap."""
    price = PRICES.get(model)
    if not price:
        return None
    size = len((request["instructions"] + request["input"] + json.dumps(request["schema"])).encode("utf-8"))
    return round((size / 3 * price[0] + max_tokens * price[2]) / 1_000_000, 6)


class OpenAIProvider:
    name = "openai"

    def __init__(self, model="gpt-5.4-mini-2026-03-17", effort="low", client=None):
        self.model, self.effort, self._client = model, effort, client
        self.settings = {"effort": effort, "max_output_tokens": MAX_OUTPUT_TOKENS}

    def complete(self, request, key=None) -> Completion:
        key = local_env().get("OPENAI_API_KEY", "").strip()
        if not key:
            return Completion(None, "OPENAI_API_KEY is not configured.", self.model, 0)
        payload = {"model": self.model, "store": False, "reasoning": {"effort": self.effort},
                   "max_output_tokens": MAX_OUTPUT_TOKENS, "instructions": request["instructions"],
                   "input": [{"role": "user", "content": request["input"]}],
                   "text": {"format": {"type": "json_schema", "name": request["schema_name"],
                                       "strict": True, "schema": request["schema"]}}}
        client = self._client or httpx.Client(timeout=httpx.Timeout(300, connect=10), follow_redirects=False)
        started = time.monotonic()
        try:
            response = client.post("https://api.openai.com/v1/responses", json=payload,
                                   headers={"Authorization": f"Bearer {key}"})
        except httpx.RequestError:
            return Completion(None, "Connection failed or timed out; delivery and cost unknown.", self.model,
                              _ms(started))
        finally:
            if self._client is None:
                client.close()
        elapsed = _ms(started)
        if response.status_code != 200:
            return Completion(None, f"Provider returned HTTP {response.status_code}.", self.model, elapsed)
        data = response.json()
        usage = data.get("usage") or {}
        i, o = usage.get("input_tokens"), usage.get("output_tokens")
        cached = (usage.get("input_tokens_details") or {}).get("cached_tokens", 0)
        base = dict(model=data.get("model", self.model), latency_ms=elapsed,
                    usage={"input_tokens": i, "output_tokens": o, "cached_input_tokens": cached},
                    cost_usd=cost(self.model, i, o, cached), stop_reason=data.get("status"))
        if data.get("status") != "completed":
            return Completion(None, "Response incomplete.", **base)
        content = [c for item in data.get("output", []) if item.get("type") == "message"
                   for c in item.get("content", [])]
        if any(c.get("type") == "refusal" for c in content):
            return Completion(None, "Model refused.", **{**base, "stop_reason": "refusal"})
        return _json_completion("".join(c.get("text", "") for c in content if c.get("type") == "output_text"), base)


class AnthropicProvider:
    """Claude via the official SDK with structured outputs.

    No server-side refusal fallbacks: a fallback would silently swap the model under evaluation,
    so a refusal is recorded as that model's outcome instead.
    """
    name = "anthropic"

    def __init__(self, model="claude-opus-5-5", effort="medium", client=None, max_tokens=MAX_OUTPUT_TOKENS):
        self.model, self.effort, self._client, self.max_tokens = model, effort, client, max_tokens
        self.settings = {"effort": effort, "max_tokens": max_tokens}

    def _get_client(self):
        if self._client is None:
            import anthropic
            key = local_env().get("ANTHROPIC_API_KEY", "").strip() or None
            # max_retries=0: a retried request after an uncertain failure may be billed twice.
            self._client = anthropic.Anthropic(api_key=key, max_retries=0, timeout=300)
        return self._client

    def complete(self, request, key=None) -> Completion:
        import anthropic
        started = time.monotonic()
        try:
            response = self._get_client().messages.create(
                model=self.model, max_tokens=self.max_tokens, system=request["instructions"],
                messages=[{"role": "user", "content": request["input"]}],
                output_config={"effort": self.effort,
                               "format": {"type": "json_schema", "schema": _anthropic_schema(request["schema"])}},
            )
        except anthropic.AuthenticationError:
            return Completion(None, "Anthropic credentials missing or invalid.", self.model, _ms(started))
        except anthropic.RateLimitError:
            return Completion(None, "Provider rate limit (HTTP 429).", self.model, _ms(started))
        except anthropic.APIStatusError as exc:
            return Completion(None, f"Provider returned HTTP {exc.status_code}.", self.model, _ms(started))
        except anthropic.APIConnectionError:
            return Completion(None, "Connection failed or timed out; delivery and cost unknown.", self.model,
                              _ms(started))
        u = response.usage
        cached = getattr(u, "cache_read_input_tokens", 0) or 0
        # Anthropic reports input_tokens excluding cache reads; normalise to "total input".
        total_in = u.input_tokens + cached
        base = dict(model=response.model, latency_ms=_ms(started),
                    usage={"input_tokens": total_in, "output_tokens": u.output_tokens, "cached_input_tokens": cached},
                    cost_usd=cost(self.model, total_in, u.output_tokens, cached), stop_reason=response.stop_reason)
        if response.stop_reason == "refusal":
            return Completion(None, "Model refused.", **base)
        if response.stop_reason == "max_tokens":
            return Completion(None, "Output truncated at max_tokens.", **base)
        return _json_completion("".join(b.text for b in response.content if b.type == "text"), base)


class ReplayProvider:
    """Serves recorded completions by request key. Free and deterministic; misses are errors."""

    def __init__(self, cache_dir: Path, name: str, model: str, settings: dict):
        self.cache_dir, self.name, self.model, self.settings = Path(cache_dir), name, model, settings

    def complete(self, request, key=None) -> Completion:
        path = self.cache_dir / f"{key}.json"
        if not path.exists():
            return Completion(None, "Replay cache miss.", self.model, 0)
        return Completion(**{**json.loads(path.read_text()), "cached": True})


def record(cache_dir: Path, key: str, completion: Completion):
    """Cache successful and failed-but-billed completions so replays reproduce the run exactly."""
    if completion.error and completion.cost_usd is None:
        return
    cache_dir.mkdir(parents=True, exist_ok=True)
    (Path(cache_dir) / f"{key}.json").write_text(json.dumps({**asdict(completion), "cached": False}, indent=1))


def _anthropic_schema(schema):
    """Drop length/count keywords; constraints are re-enforced locally by pydantic."""
    drop = {"minLength", "maxLength", "minItems", "maxItems", "title"}
    if isinstance(schema, dict):
        return {k: _anthropic_schema(v) for k, v in schema.items()
                if k not in drop or (k == "title" and not isinstance(v, str))}
    if isinstance(schema, list):
        return [_anthropic_schema(v) for v in schema]
    return schema


def _json_completion(text, base):
    try:
        return Completion(json.loads(text), None, **base)
    except (ValueError, TypeError):
        return Completion(None, "Response was not valid JSON.", **base)


def _ms(started):
    return int((time.monotonic() - started) * 1000)

"""Provider-agnostic structured-output client (Anthropic or OpenAI), with an on-disk cache.

- The API key comes only from the environment / .env (see config.get_api_key); never logged.
- Every response is cached by a hash of (provider, model, settings, prompts, schema, repeat), so
  re-running costs nothing and the evaluation is reproducible from the cache.
- Temperature: config asks for 0. OpenAI chat models accept it. Current Claude models
  (Opus 5.6 / Sonnet 5.6) reject sampling parameters, so for Anthropic it is not sent and we
  measure run-to-run consistency instead (phase 6). Recorded per call as `temperature_sent`.
"""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from pydantic import BaseModel, ValidationError

from uw_doc_assistant.config import get_api_key

ANTHROPIC_FALLBACK_BETA = "server-side-fallback-2026-07-01"


@dataclass
class LLMResult:
    parsed: dict | None  # validated output as a plain dict; None if unusable
    stop_reason: str
    model_requested: str
    model_served: str
    input_tokens: int
    output_tokens: int
    latency_s: float
    cost_usd: float
    temperature_sent: float | None
    cached: bool = False
    error: str | None = None
    extra: dict = field(default_factory=dict)


def price(cfg: dict, model: str, input_tokens: int, output_tokens: int) -> float:
    p = cfg["llm"]["pricing_usd_per_mtok"].get(model)
    if p is None:
        return float("nan")
    return round(input_tokens / 1e6 * p["input"] + output_tokens / 1e6 * p["output"], 6)


class StructuredLLM:
    """Call an LLM for one structured extraction. `call()` is the only public method."""

    def __init__(self, cfg: dict, cache_dir: Path | None = None, client=None):
        self.cfg = cfg
        self.llm = cfg["llm"]
        self.provider = self.llm["provider"]
        self.cache_dir = cache_dir
        self._client = client  # injectable for tests (never a real network call in tests)

    # ------------------------------------------------------------------ cache
    def _key(self, system: str, user: str, schema: type[BaseModel], repeat: int) -> str:
        blob = json.dumps(
            {
                "provider": self.provider,
                "model": self.llm["model"],
                "effort": self.llm.get("effort"),
                "temperature": self.llm.get("temperature"),
                "max_tokens": self.llm["max_tokens"],
                "system": system,
                "user": user,
                "schema": schema.model_json_schema(),
                "repeat": repeat,
            },
            sort_keys=True,
        )
        return hashlib.sha256(blob.encode()).hexdigest()[:32]

    def call(self, system: str, user: str, schema: type[BaseModel], repeat: int = 0) -> LLMResult:
        key = self._key(system, user, schema, repeat)
        path = self.cache_dir / f"{key}.json" if self.cache_dir else None
        if path and path.exists():
            data = json.loads(path.read_text())
            return LLMResult(**{**data, "cached": True})
        t0 = time.perf_counter()
        if self.provider == "anthropic":
            res = self._call_anthropic(system, user, schema)
        elif self.provider == "openai":
            res = self._call_openai(system, user, schema)
        else:
            raise ValueError(f"unknown provider {self.provider!r}")
        res.latency_s = round(time.perf_counter() - t0, 2)
        if path and res.error is None:  # never cache failures
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(asdict(res), indent=1))
        return res

    # ------------------------------------------------------------- providers
    def _client_or_new(self):
        if self._client is not None:
            return self._client
        key = get_api_key(self.provider)
        if not key:
            raise RuntimeError(
                f"No API key for {self.provider}. Put it in .env (see .env.example)."
            )
        if self.provider == "anthropic":
            import anthropic

            # base_url is explicit so a stray ANTHROPIC_BASE_URL in the shell is never used
            self._client = anthropic.Anthropic(
                api_key=key, base_url=self.llm["base_url"], max_retries=3
            )
        else:
            import openai

            self._client = openai.OpenAI(api_key=key, max_retries=3)
        return self._client

    def _call_anthropic(self, system, user, schema) -> LLMResult:
        client = self._client_or_new()
        model = self.llm["model"]
        kwargs = {
            "model": model,
            "max_tokens": self.llm["max_tokens"],
            "system": system,
            "messages": [{"role": "user", "content": user}],
            "output_format": schema,
            "output_config": {"effort": self.llm["effort"]},
        }
        if self.llm.get("refusal_fallback", True):
            kwargs["betas"] = [ANTHROPIC_FALLBACK_BETA]
            kwargs["fallbacks"] = "default"
        try:
            resp = client.beta.messages.parse(**kwargs)
        except (ValidationError, json.JSONDecodeError) as e:  # cut-off or invalid JSON
            return self._failed(model, f"invalid JSON: {type(e).__name__}")
        u = resp.usage
        served = getattr(resp, "model", model) or model
        parsed = None
        error = None
        if resp.stop_reason != "end_turn":  # refusal, max_tokens, schema_enforcement_failed
            error = f"stop_reason={resp.stop_reason}"
        elif resp.parsed_output is None:
            error = "empty output"
        else:
            parsed = resp.parsed_output.model_dump(mode="json")
        return LLMResult(
            parsed=parsed,
            stop_reason=str(resp.stop_reason),
            model_requested=model,
            model_served=served,
            input_tokens=u.input_tokens,
            output_tokens=u.output_tokens,
            latency_s=0.0,
            cost_usd=price(self.cfg, served, u.input_tokens, u.output_tokens),
            temperature_sent=None,
            error=error,
        )

    def _call_openai(self, system, user, schema) -> LLMResult:
        client = self._client_or_new()
        model = self.llm["model"]
        temp = self.llm.get("temperature")
        resp = client.chat.completions.parse(
            model=model,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
            response_format=schema,
            temperature=temp,
            max_completion_tokens=self.llm["max_tokens"],
        )
        choice = resp.choices[0]
        msg = choice.message
        error = None
        parsed = None
        if getattr(msg, "refusal", None):
            error = "refusal"
        elif choice.finish_reason != "stop" or msg.parsed is None:
            error = f"finish_reason={choice.finish_reason}"
        else:
            parsed = msg.parsed.model_dump(mode="json")
        u = resp.usage
        return LLMResult(
            parsed=parsed,
            stop_reason=str(choice.finish_reason),
            model_requested=model,
            model_served=resp.model,
            input_tokens=u.prompt_tokens,
            output_tokens=u.completion_tokens,
            latency_s=0.0,
            cost_usd=price(self.cfg, model, u.prompt_tokens, u.completion_tokens),
            temperature_sent=temp,
            error=error,
        )

    def _failed(self, model: str, error: str) -> LLMResult:
        return LLMResult(None, "error", model, model, 0, 0, 0.0, 0.0, None, error=error)

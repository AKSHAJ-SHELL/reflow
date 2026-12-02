"""publik API as a model provider (`REFLOW_PROVIDER=publik`). OWNER: AGENT (task Z-04).

Contract
--------
    load_publik_model(config) -> Model     # config as load_config returns it

The key is this computer's publik install key, which Sign in with publik stores
(reflow.publik.resolve_provider); REFLOW_API_KEY is not used. The model name is
config["model"] only, a publik tier such as `publik-smart` or a `vendor/model`
name from publik's GET /models. Calls go through reflow.llm's OpenAI-compatible
adapter. A 402 (no plan, no use left) raises ModelError that names
`reflow publik plan`, which offers Get a plan and Use my own key.
"""
from __future__ import annotations

from reflow import publik
from reflow.llm import Completion, ModelError, load_model

PROVIDER = "publik"
PLAN_HINT = "To get a publik plan or switch to your own key, run: reflow publik plan"


class PublikModel:
    def __init__(self, inner) -> None:
        self._inner = inner

    def complete(self, system: str, prompt: str, *, max_tokens: int | None = None) -> Completion:
        try:
            return self._inner.complete(system, prompt, max_tokens=max_tokens)
        except ModelError as exc:
            if "HTTP 402" in str(exc):
                raise ModelError(f"publik: {exc}. {PLAN_HINT}") from exc
            raise


def load_publik_model(config: dict) -> PublikModel:
    if not str(config.get("model") or "").strip():
        raise ModelError("set REFLOW_MODEL to a publik model, for example publik-smart")
    kind, base_url, key = publik.resolve_provider()
    if kind != "publik":
        raise ModelError("REFLOW_PROVIDER is publik, but this computer isn't set to use publik "
                         f"(sign in with publik, or you chose your own key). {PLAN_HINT}")
    base = base_url.rstrip("/")
    base = base[: -len("/v1")] if base.endswith("/v1") else base   # reflow.llm adds /v1/chat/completions
    inner = load_model({**config, "provider": "openai-compatible", "api_key": key, "base_url": base})
    return PublikModel(inner)

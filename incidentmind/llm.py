"""Groq chat completion with a fallback model and clean-up of reasoning tags."""

from __future__ import annotations

import re

from groq import Groq

from . import config

_THINK = re.compile(r"<think>.*?</think>", re.DOTALL)


class LLMError(RuntimeError):
    pass


def chat(system: str, user: str, max_tokens: int = 1400) -> tuple[str, str]:
    """Return (answer, model_used). Tries each configured model in turn."""
    client = Groq(api_key=config.GROQ_API_KEY or None)
    errors = []
    for model in config.LLM_MODELS:
        try:
            resp = client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                temperature=0.2,
                max_tokens=max_tokens,
            )
            text = _THINK.sub("", resp.choices[0].message.content or "").strip()
            if text:
                return text, model
            errors.append(f"{model}: empty response")
        except Exception as exc:  # network error, rate limit, bad model name...
            errors.append(f"{model}: {exc}")
    raise LLMError("All models failed: " + " | ".join(errors))

"""Launch settings, passed from ``moodcheck web`` to the Streamlit app through environment
variables (never through files, so nothing is written to disk to configure the app)."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass

_PREFIX = "MOODCHECK_WEB_"
DEFAULT_LLM_MODEL = "llama3.2"
DEFAULT_OLLAMA_URL = "http://localhost:11434"


@dataclass(frozen=True)
class Settings:
    engine: str = "eliza"  # "eliza" or "ollama"
    llm_model: str = DEFAULT_LLM_MODEL
    ollama_url: str = DEFAULT_OLLAMA_URL
    allow_remote_llm: bool = False
    country: str | None = None  # normalized two-letter code, or None for the US default

    def to_env(self) -> dict[str, str]:
        env = {
            f"{_PREFIX}ENGINE": self.engine,
            f"{_PREFIX}LLM_MODEL": self.llm_model,
            f"{_PREFIX}OLLAMA_URL": self.ollama_url,
            f"{_PREFIX}ALLOW_REMOTE_LLM": "1" if self.allow_remote_llm else "0",
        }
        if self.country:
            env[f"{_PREFIX}COUNTRY"] = self.country
        return env

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> Settings:
        env = os.environ if env is None else env
        engine = env.get(f"{_PREFIX}ENGINE", "eliza")
        return cls(
            engine=engine if engine in ("eliza", "ollama") else "eliza",
            llm_model=env.get(f"{_PREFIX}LLM_MODEL") or DEFAULT_LLM_MODEL,
            ollama_url=env.get(f"{_PREFIX}OLLAMA_URL") or DEFAULT_OLLAMA_URL,
            allow_remote_llm=env.get(f"{_PREFIX}ALLOW_REMOTE_LLM") == "1",
            country=env.get(f"{_PREFIX}COUNTRY") or None,
        )

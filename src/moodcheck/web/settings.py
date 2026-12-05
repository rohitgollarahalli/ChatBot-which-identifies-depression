"""Launch settings, passed from ``moodcheck web`` to the Streamlit app through environment
variables (never through files, so nothing is written to disk to configure the app)."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass

PREFIX = "MOODCHECK_WEB_"
DEFAULT_LLM_MODEL = "llama3.2"
DEFAULT_OLLAMA_URL = "http://localhost:11434"
DEFAULT_PORT = 8501


@dataclass(frozen=True)
class Settings:
    engine: str = "eliza"  # "eliza" or "ollama"
    llm_model: str = DEFAULT_LLM_MODEL
    ollama_url: str = DEFAULT_OLLAMA_URL
    allow_remote_llm: bool = False
    country: str | None = None  # normalized two-letter code, or None for the US default
    port: int = DEFAULT_PORT  # the port the server listens on; the app checks Host against it

    def to_env(self) -> dict[str, str]:
        env = {
            f"{PREFIX}ENGINE": self.engine,
            f"{PREFIX}LLM_MODEL": self.llm_model,
            f"{PREFIX}OLLAMA_URL": self.ollama_url,
            f"{PREFIX}ALLOW_REMOTE_LLM": "1" if self.allow_remote_llm else "0",
            f"{PREFIX}PORT": str(self.port),
        }
        if self.country:
            env[f"{PREFIX}COUNTRY"] = self.country
        return env

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> Settings:
        env = os.environ if env is None else env
        engine = env.get(f"{PREFIX}ENGINE", "eliza")
        try:
            port = int(env.get(f"{PREFIX}PORT", ""))
        except ValueError:
            port = DEFAULT_PORT
        return cls(
            port=port if 0 < port < 65536 else DEFAULT_PORT,
            engine=engine if engine in ("eliza", "ollama") else "eliza",
            llm_model=env.get(f"{PREFIX}LLM_MODEL") or DEFAULT_LLM_MODEL,
            ollama_url=env.get(f"{PREFIX}OLLAMA_URL") or DEFAULT_OLLAMA_URL,
            allow_remote_llm=env.get(f"{PREFIX}ALLOW_REMOTE_LLM") == "1",
            country=env.get(f"{PREFIX}COUNTRY") or None,
        )

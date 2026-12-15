"""Configuration, read from environment variables only."""
import os
from dataclasses import dataclass


class ConfigError(RuntimeError):
    pass


# Must be set and non-empty. There is deliberately no fallback in code: a container started
# without them should stop with a clear message, not run with a value nobody chose.
REQUIRED = ("LLM_MODEL", "DB_PATH")

DEFAULTS = {
    "LLM_BASE_URL": "http://ollama:11434/v1",
    "LLM_MODEL": "",
    "LLM_API_KEY": "",
    "DB_PATH": "",
    "RATE_LIMIT_PER_MINUTE": "60",
    "LLM_TIMEOUT_SECONDS": "300",
    "LLM_AUTO_PULL": "true",
    "SAFETY_LLM_CHECK": "true",
    "TRUST_PROXY": "false",
}

_TRUE = {"1", "true", "yes", "on"}
_FALSE = {"0", "false", "no", "off"}


@dataclass(frozen=True)
class Settings:
    llm_base_url: str
    llm_model: str
    llm_api_key: str
    db_path: str
    rate_limit_per_minute: int
    llm_timeout: float
    auto_pull: bool
    safety_llm_check: bool
    trust_proxy: bool


def load_settings(env=None) -> Settings:
    env = os.environ if env is None else env
    raw = {k: env.get(k, d).strip() for k, d in DEFAULTS.items()}
    problems = [
        f"{name} is required but is missing or empty"
        for name in REQUIRED
        if not raw[name]
    ]

    def positive(name):
        try:
            value = float(raw[name])
            if value <= 0:
                raise ValueError
            return value
        except ValueError:
            problems.append(f"{name} must be a positive number, got {raw[name]!r}")
            return 1.0

    def boolean(name):
        value = raw[name].lower()
        if value not in _TRUE | _FALSE:
            problems.append(f"{name} must be true or false, got {raw[name]!r}")
        return value in _TRUE

    if not raw["LLM_BASE_URL"].startswith(("http://", "https://")):
        problems.append(f"LLM_BASE_URL must start with http:// or https://, got {raw['LLM_BASE_URL']!r}")

    settings = Settings(
        llm_base_url=raw["LLM_BASE_URL"].rstrip("/"),
        llm_model=raw["LLM_MODEL"],
        llm_api_key=raw["LLM_API_KEY"],
        db_path=raw["DB_PATH"],
        rate_limit_per_minute=int(positive("RATE_LIMIT_PER_MINUTE")),
        llm_timeout=positive("LLM_TIMEOUT_SECONDS"),
        auto_pull=boolean("LLM_AUTO_PULL"),
        safety_llm_check=boolean("SAFETY_LLM_CHECK"),
        trust_proxy=boolean("TRUST_PROXY"),
    )
    if problems:
        raise ConfigError(
            "Invalid configuration:\n  - "
            + "\n  - ".join(problems)
            + "\nSet these in .env (see .env.example) or as environment variables."
        )
    return settings

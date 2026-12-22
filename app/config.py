"""Configuration, read from environment variables only."""
import os
from dataclasses import dataclass


class ConfigError(RuntimeError):
    pass


# Must be set and non-empty. There is deliberately no fallback in code: a container started
# without them should stop with a clear message, not run with a value nobody chose.
REQUIRED = ("LLM_MODEL", "DB_PATH")  # DB_PATH only without DATABASE_URL

DEFAULTS = {
    "LLM_BASE_URL": "http://ollama:11434/v1",
    "LLM_MODEL": "",
    "LLM_API_KEY": "",
    "DATABASE_URL": "",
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
    database: str  # a postgresql:// address, or the path of a SQLite file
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
        if not raw[name] and not (name == "DB_PATH" and raw["DATABASE_URL"])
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

    if raw["DATABASE_URL"] and not raw["DATABASE_URL"].startswith("postgresql://"):
        problems.append("DATABASE_URL must start with postgresql://")

    settings = Settings(
        llm_base_url=raw["LLM_BASE_URL"].rstrip("/"),
        llm_model=raw["LLM_MODEL"],
        llm_api_key=raw["LLM_API_KEY"],
        database=raw["DATABASE_URL"] or raw["DB_PATH"],
        rate_limit_per_minute=int(positive("RATE_LIMIT_PER_MINUTE")),
        llm_timeout=positive("LLM_TIMEOUT_SECONDS"),
        auto_pull=boolean("LLM_AUTO_PULL"),
        safety_llm_check=boolean("SAFETY_LLM_CHECK"),
        trust_proxy=boolean("TRUST_PROXY"),
    )
    _stop_on(problems)
    return settings


def _stop_on(problems: list[str]):
    if problems:
        raise ConfigError(
            "Invalid configuration:\n  - "
            + "\n  - ".join(problems)
            + "\nSet these in .env (see .env.example) or as environment variables."
        )


@dataclass(frozen=True)
class GatewaySettings:
    llm_base_url: str
    llm_api_key: str
    llm_timeout: float
    parallel: int
    max_waiting: int


def load_gateway_settings(env=None) -> GatewaySettings:
    """Settings of the AI gateway (app/gateway.py)."""
    env = os.environ if env is None else env
    url = env.get("LLM_BASE_URL", "").strip().rstrip("/")
    problems = []
    if not url.startswith(("http://", "https://")):
        problems.append(f"LLM_BASE_URL must start with http:// or https://, got {url!r}")
    numbers = {}
    for name, default in (("LLM_TIMEOUT_SECONDS", "300"), ("GATEWAY_PARALLEL", "1"), ("GATEWAY_MAX_WAITING", "20")):
        value = env.get(name, default).strip()
        if not value.isdigit() or int(value) < 1:
            problems.append(f"{name} must be a whole number above 0, got {value!r}")
        else:
            numbers[name] = int(value)
    _stop_on(problems)
    return GatewaySettings(
        llm_base_url=url,
        llm_api_key=env.get("LLM_API_KEY", "").strip(),
        llm_timeout=numbers["LLM_TIMEOUT_SECONDS"],
        parallel=numbers["GATEWAY_PARALLEL"],
        max_waiting=numbers["GATEWAY_MAX_WAITING"],
    )

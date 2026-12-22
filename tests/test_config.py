import pytest

from app.config import ConfigError, load_settings

GOOD = {"LLM_MODEL": "llama3.2:3b", "DB_PATH": "/data/debates.db"}


def test_minimal_config_uses_documented_defaults():
    s = load_settings(GOOD)
    assert s.llm_base_url == "http://ollama:11434/v1" and s.llm_api_key == ""
    assert s.rate_limit_per_minute == 60 and s.auto_pull is True and s.trust_proxy is False


@pytest.mark.parametrize("name", ["LLM_MODEL", "DB_PATH"])
@pytest.mark.parametrize("value", [None, "", "   "])
def test_missing_or_empty_required_value_fails_and_names_it(name, value):
    env = dict(GOOD)
    if value is None:
        del env[name]
    else:
        env[name] = value
    with pytest.raises(ConfigError, match=f"{name} is required"):
        load_settings(env)


def test_all_problems_are_reported_at_once():
    with pytest.raises(ConfigError) as exc:
        load_settings({"LLM_BASE_URL": "ollama:11434", "RATE_LIMIT_PER_MINUTE": "many", "TRUST_PROXY": "maybe"})
    message = str(exc.value)
    for name in ("LLM_MODEL", "DB_PATH", "LLM_BASE_URL", "RATE_LIMIT_PER_MINUTE", "TRUST_PROXY", ".env.example"):
        assert name in message


def test_trailing_slash_and_spaces_are_cleaned():
    assert load_settings({**GOOD, "LLM_BASE_URL": " http://x:1/v1/ "}).llm_base_url == "http://x:1/v1"


def test_a_database_url_replaces_the_file_path():
    url = "postgresql://debates@db:5432/debates"
    assert load_settings({"LLM_MODEL": "m", "DATABASE_URL": url}).database == url
    with pytest.raises(ConfigError, match="DATABASE_URL"):
        load_settings({**GOOD, "DATABASE_URL": "mysql://x"})

import pytest

from weather_bot.config import Config, ConfigError

XAI_VALUE = "xai-test-value-abc"
OWM_VALUE = "owm-test-value-xyz"


@pytest.fixture
def no_env_file(tmp_path):
    return str(tmp_path / "missing.env")


def test_missing_key_fails_with_its_name_but_no_values(monkeypatch, no_env_file):
    monkeypatch.setenv("XAI_API_KEY", XAI_VALUE)
    monkeypatch.delenv("OPENWEATHER_API_KEY", raising=False)

    with pytest.raises(ConfigError) as excinfo:
        Config.load(env_file=no_env_file)

    message = str(excinfo.value)
    assert "OPENWEATHER_API_KEY" in message
    assert "XAI_API_KEY" not in message
    assert XAI_VALUE not in message


def test_blank_keys_count_as_missing(monkeypatch, no_env_file):
    monkeypatch.setenv("XAI_API_KEY", "   ")
    monkeypatch.setenv("OPENWEATHER_API_KEY", "")

    with pytest.raises(ConfigError, match="XAI_API_KEY, OPENWEATHER_API_KEY"):
        Config.load(env_file=no_env_file)


def test_keys_load_from_env_file(monkeypatch, tmp_path):
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    monkeypatch.delenv("OPENWEATHER_API_KEY", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text(f"XAI_API_KEY={XAI_VALUE}\nOPENWEATHER_API_KEY={OWM_VALUE}\n")

    config = Config.load(env_file=str(env_file))

    assert config.xai_api_key == XAI_VALUE
    assert config.openweather_api_key == OWM_VALUE


def test_config_repr_and_redact_hide_key_values():
    config = Config(xai_api_key=XAI_VALUE, openweather_api_key=OWM_VALUE)

    assert XAI_VALUE not in repr(config)
    assert OWM_VALUE not in repr(config)
    assert config.redact(f"bad key {XAI_VALUE} url?appid={OWM_VALUE}") == (
        "bad key *** url?appid=***"
    )

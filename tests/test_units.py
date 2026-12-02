"""Units come from the app (UI toggle), never from the model."""

import json

import pytest

from tests.fakes import FAKE_KEY, GEOCODE_CHICAGO, FakeResponse, FakeSession
from weather_bot.tools import build_tools
from weather_bot.weather_client import CURRENT_URL, FORECAST_URL, GEOCODE_URL, WeatherClient

CURRENT_PAYLOAD = {
    "main": {"temp": 10.0, "feels_like": 8.0, "humidity": 60},
    "wind": {"speed": 4.0},
    "weather": [{"description": "clear sky"}],
}
FORECAST_PAYLOAD = {
    "city": {"timezone": 0},
    "list": [
        {
            "dt": 1_700_000_000,
            "main": {"temp_max": 12.0, "temp_min": 5.0},
            "weather": [{"description": "light rain"}],
            "wind": {"speed": 3.0},
            "pop": 0.4,
        }
    ],
}


def make_session():
    return FakeSession(
        {
            GEOCODE_URL: lambda url, params: FakeResponse(payload=GEOCODE_CHICAGO),
            CURRENT_URL: lambda url, params: FakeResponse(payload=CURRENT_PAYLOAD),
            FORECAST_URL: lambda url, params: FakeResponse(payload=FORECAST_PAYLOAD),
        }
    )


@pytest.mark.parametrize(
    ("units", "labels"),
    [
        ("metric", {"temperature": "°C", "wind_speed": "m/s"}),
        ("imperial", {"temperature": "°F", "wind_speed": "mph"}),
    ],
)
@pytest.mark.parametrize("tool_name", ["get_current_weather", "get_weather_forecast"])
def test_app_selected_units_reach_both_tools(units, labels, tool_name):
    session = make_session()
    tools = {t.name: t for t in build_tools(WeatherClient(FAKE_KEY, session=session), units)}

    result = json.loads(tools[tool_name].invoke({"location": "Chicago"}))

    weather_call = next(c for c in session.calls if not c["url"].startswith(GEOCODE_URL))
    assert weather_call["params"]["units"] == units
    assert result["units"] == labels


def test_no_tool_exposes_a_units_argument_to_the_model():
    tools = build_tools(WeatherClient(FAKE_KEY, session=make_session()), "metric")

    for t in tools:
        assert list(t.args) == ["location"], t.name


def test_model_supplied_units_argument_is_ignored():
    session = make_session()
    tools = {t.name: t for t in build_tools(WeatherClient(FAKE_KEY, session=session), "metric")}

    tools["get_current_weather"].invoke({"location": "Chicago", "units": "imperial"})

    weather_call = next(c for c in session.calls if c["url"].startswith(CURRENT_URL))
    assert weather_call["params"]["units"] == "metric"

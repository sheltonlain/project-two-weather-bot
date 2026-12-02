import json

from tests.fakes import FAKE_KEY, GEOCODE_CHICAGO, FakeResponse, FakeSession
from weather_bot.config import Config
from weather_bot.tools import build_tools
from weather_bot.weather_client import (
    CURRENT_URL,
    GEOCODE_URL,
    INVALID_LOCATION,
    LOCATION_NOT_FOUND,
    WeatherClient,
)

CURRENT_CHICAGO = {
    "main": {"temp": 41.5, "feels_like": 35.2, "humidity": 70},
    "wind": {"speed": 12.3},
    "weather": [{"description": "light rain"}],
}


def chicago_session():
    return FakeSession(
        {
            GEOCODE_URL: lambda url, params: FakeResponse(200, GEOCODE_CHICAGO),
            CURRENT_URL: lambda url, params: FakeResponse(200, CURRENT_CHICAGO),
        }
    )


def test_current_weather_returns_structured_data_with_resolved_location():
    client = WeatherClient(FAKE_KEY, session=chicago_session())

    result = client.get_current_weather("Chicago")

    assert result == {
        "location": "Chicago, Illinois, US",
        "temperature": 41.5,
        "feels_like": 35.2,
        "humidity_percent": 70,
        "wind_speed": 12.3,
        "conditions": "light rain",
        "units": {"temperature": "°F", "wind_speed": "mph"},
    }


def test_weather_is_fetched_for_top_match_coordinates_in_requested_units():
    session = chicago_session()
    WeatherClient(FAKE_KEY, session=session).get_current_weather("Chicago", units="metric")

    weather_call = session.calls[1]
    assert weather_call["params"]["lat"] == 41.88
    assert weather_call["params"]["lon"] == -87.62
    assert weather_call["params"]["units"] == "metric"


def test_geocoding_requests_up_to_five_matches():
    session = chicago_session()
    WeatherClient(FAKE_KEY, session=session).get_current_weather("Chicago")

    assert session.calls[0]["params"]["limit"] == Config.GEOCODE_MATCH_LIMIT == 5


def test_every_request_has_a_ten_second_timeout():
    session = chicago_session()
    WeatherClient(FAKE_KEY, session=session).get_current_weather("Chicago")

    assert session.calls
    assert all(call["timeout"] == 10 for call in session.calls)


def test_unknown_place_is_location_not_found_with_no_weather_call():
    session = FakeSession({GEOCODE_URL: lambda url, params: FakeResponse(200, [])})

    result = WeatherClient(FAKE_KEY, session=session).get_current_weather("Narnia")

    assert result == {"error": LOCATION_NOT_FOUND}
    assert [call["url"] for call in session.calls] == [GEOCODE_URL]


def test_invalid_city_makes_no_request_at_all():
    session = FakeSession({})

    result = WeatherClient(FAKE_KEY, session=session).get_current_weather("Chicago&appid=x")

    assert result == {"error": INVALID_LOCATION}
    assert session.calls == []


def test_tool_takes_only_a_location_and_returns_json():
    client = WeatherClient(FAKE_KEY, session=chicago_session())
    (current_tool,) = build_tools(client)

    assert current_tool.name == "get_current_weather"
    assert set(current_tool.args) == {"location"}
    assert json.loads(current_tool.invoke({"location": "Chicago"}))["location"] == (
        "Chicago, Illinois, US"
    )

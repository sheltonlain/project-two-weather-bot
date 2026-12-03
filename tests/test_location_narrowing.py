from tests.fakes import FAKE_KEY, FakeResponse, FakeSession
from weather_bot.weather_client import CURRENT_URL, GEOCODE_URL, WeatherClient

CURRENT_ANY = {
    "main": {"temp": 50, "feels_like": 48, "humidity": 60},
    "wind": {"speed": 5},
    "weather": [{"description": "clear sky"}],
}


def place(state, country, lat, lon, name="Springfield"):
    return {"name": name, "state": state, "country": country, "lat": lat, "lon": lon}


# The order OpenWeather really returns for "Springfield, Missouri": it ignores the state.
SPRINGFIELDS = [
    place("Illinois", "US", 39.8, -89.6),
    place("Massachusetts", "US", 42.1, -72.6),
    place("Missouri", "US", 37.2, -93.3),
    place("Ohio", "US", 39.9, -83.8),
    place("Oregon", "US", 44.0, -123.0),
]


def current_weather_for(query, geocode_matches=SPRINGFIELDS):
    session = FakeSession(
        {
            GEOCODE_URL: lambda url, params: FakeResponse(200, geocode_matches),
            CURRENT_URL: lambda url, params: FakeResponse(200, CURRENT_ANY),
        }
    )
    result = WeatherClient(FAKE_KEY, session=session).get_current_weather(query)
    weather_params = session.calls[1]["params"]
    return result, (weather_params["lat"], weather_params["lon"])


def test_plain_name_uses_the_top_match_with_no_extra_fields():
    result, coords = current_weather_for("Springfield")

    assert result["location"] == "Springfield, Illinois, US"
    assert coords == (39.8, -89.6)
    assert set(result) == {
        "location",
        "temperature",
        "feels_like",
        "humidity_percent",
        "wind_speed",
        "conditions",
        "units",
    }


def test_correction_naming_a_state_resolves_to_that_state():
    result, coords = current_weather_for("Springfield, Missouri")

    assert result["location"] == "Springfield, Missouri, US"
    assert coords == (37.2, -93.3)


def test_qualifiers_match_state_and_country_ignoring_case():
    result, _ = current_weather_for("springfield, ohio, us")

    assert result["location"] == "Springfield, Ohio, US"


def test_qualifier_matching_nothing_falls_back_to_the_top_match():
    result, coords = current_weather_for("Springfield, MO")

    assert result["location"] == "Springfield, Illinois, US"
    assert coords == (39.8, -89.6)

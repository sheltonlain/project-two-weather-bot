import json
from datetime import UTC, datetime, timedelta

from tests.fakes import FAKE_KEY, GEOCODE_CHICAGO, FakeResponse, FakeSession
from weather_bot.tools import build_tools
from weather_bot.weather_client import FORECAST_URL, GEOCODE_URL, WeatherClient

CHICAGO_OFFSET = -6 * 3600  # UTC-6


def entry(utc, temp_max=50.0, temp_min=40.0, description="clear sky", pop=0.0, wind=5.0):
    """One OpenWeather 3-hour forecast entry at the given UTC time ("YYYY-MM-DD HH:MM")."""
    dt = int(datetime.strptime(utc, "%Y-%m-%d %H:%M").replace(tzinfo=UTC).timestamp())
    return {
        "dt": dt,
        "main": {"temp": (temp_max + temp_min) / 2, "temp_max": temp_max, "temp_min": temp_min},
        "weather": [{"description": description}],
        "pop": pop,
        "wind": {"speed": wind},
    }


def test_entries_are_grouped_by_local_day_not_utc():
    entries = [
        entry("2026-12-01 18:00"),  # local Dec 1, 12:00
        entry("2026-12-02 03:00"),  # local Dec 1, 21:00 (UTC already says Dec 2)
        entry("2026-12-02 09:00"),  # local Dec 2, 03:00
    ]

    days = WeatherClient.summarize_forecast(entries, CHICAGO_OFFSET)

    assert [d["date"] for d in days] == ["2026-12-01", "2026-12-02"]
    assert [d["weekday"] for d in days] == ["Tuesday", "Wednesday"]


def test_daily_summary_has_high_low_condition_precipitation_and_wind():
    entries = [
        entry("2026-12-01 15:00", 50.0, 41.0, "light rain", pop=0.2, wind=4.0),
        entry("2026-12-01 18:00", 58.0, 47.0, "overcast clouds", pop=0.75, wind=6.0),
        entry("2026-12-01 21:00", 54.0, 45.0, "light rain", pop=0.4, wind=9.0),
    ]

    (day,) = WeatherClient.summarize_forecast(entries, CHICAGO_OFFSET)

    assert day == {
        "date": "2026-12-01",
        "weekday": "Tuesday",
        "high": 58.0,
        "low": 41.0,
        "condition": "light rain",
        "precip_chance_percent": 75,
        "avg_wind_speed": 6.3,
    }


def forty_entry_forecast():
    """A realistic 5-day response: 40 entries, 3 hours apart, Chicago timezone."""
    start = datetime(2026, 12, 1, 12, 0)
    return {
        "list": [
            entry((start + timedelta(hours=3 * i)).strftime("%Y-%m-%d %H:%M"), wind=float(i % 7))
            for i in range(40)
        ],
        "city": {"name": "Chicago", "timezone": CHICAGO_OFFSET},
    }


def test_forecast_tool_takes_only_a_location_and_returns_compact_daily_summaries():
    session = FakeSession(
        {
            GEOCODE_URL: lambda url, params: FakeResponse(200, GEOCODE_CHICAGO),
            FORECAST_URL: lambda url, params: FakeResponse(200, forty_entry_forecast()),
        }
    )
    tools = {t.name: t for t in build_tools(WeatherClient(FAKE_KEY, session=session))}

    assert "get_weather_forecast" in tools
    forecast_tool = tools["get_weather_forecast"]
    assert set(forecast_tool.args) == {"location"}

    raw = forecast_tool.invoke({"location": "Chicago"})
    result = json.loads(raw)

    assert result["location"] == "Chicago, Illinois, US"
    assert result["units"] == {"temperature": "°F", "wind_speed": "mph"}
    assert [d["date"] for d in result["days"]] == [
        "2026-12-01",
        "2026-12-02",
        "2026-12-03",
        "2026-12-04",
        "2026-12-05",
        "2026-12-06",
    ]
    assert set(result) == {"location", "units", "days"}  # no raw 3-hour entries
    assert len(raw) < 1500  # roughly 200-300 tokens, vs ~40 raw entries

    forecast_call = session.calls[1]
    assert forecast_call["url"] == FORECAST_URL
    assert (forecast_call["params"]["lat"], forecast_call["params"]["lon"]) == (41.88, -87.62)
    assert forecast_call["params"]["units"] == "imperial"

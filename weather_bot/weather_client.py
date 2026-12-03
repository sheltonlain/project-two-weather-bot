"""All OpenWeather access: city validation, geocoding, current weather and the
5-day forecast (summarized into local days).

Every public method returns a plain dict. Failures never raise: they become a
fixed {"error": ...} result, because raw exception text can contain request
URLs, and those URLs contain the OpenWeather key.
"""

import logging
import re
from collections import Counter
from datetime import datetime, timedelta, timezone

import requests

from weather_bot.config import Config

logger = logging.getLogger(__name__)

# Characters allowed in a place name besides letters.
_ALLOWED_PUNCTUATION = set(" ,.-'’")

# Matches the key parameter in any request URL that ends up in an error message.
_APPID_PATTERN = re.compile(r"appid=[^&\s'\")]+", re.IGNORECASE)

GEOCODE_URL = "https://api.openweathermap.org/geo/1.0/direct"
CURRENT_URL = "https://api.openweathermap.org/data/2.5/weather"
FORECAST_URL = "https://api.openweathermap.org/data/2.5/forecast"

SERVICE_UNAVAILABLE = "Weather service unavailable. Please try again later."
LOCATION_NOT_FOUND = "Location not found. Check the spelling or add a state or country."
INVALID_LOCATION = (
    "Invalid location name. Use only letters, spaces, commas, periods, hyphens "
    "and apostrophes (max 100 characters)."
)

UNIT_LABELS = {
    "imperial": {"temperature": "°F", "wind_speed": "mph"},
    "metric": {"temperature": "°C", "wind_speed": "m/s"},
}


class _WeatherServiceError(Exception):
    """Internal signal that an OpenWeather request failed (already logged)."""


class WeatherClient:
    def __init__(self, api_key: str, session=None):
        self._api_key = api_key
        self._session = session or requests.Session()

    @staticmethod
    def validate_city(city: str) -> bool:
        """Return True if city is a plausible place name safe to send to OpenWeather.

        Allowed: letters (any script), spaces, commas, periods, hyphens, apostrophes.
        Must contain at least one letter and be at most CITY_MAX_LENGTH characters.
        """
        if not isinstance(city, str):
            return False
        city = city.strip()
        if not city or len(city) > Config.CITY_MAX_LENGTH:
            return False
        if not any(ch.isalpha() for ch in city):
            return False
        return all(ch.isalpha() or ch in _ALLOWED_PUNCTUATION for ch in city)

    def get_current_weather(self, city: str, units: str = "imperial") -> dict:
        """Geocode city, then return current conditions for the top match."""

        def build(data: dict) -> dict:
            return {
                "temperature": data["main"]["temp"],
                "feels_like": data["main"]["feels_like"],
                "humidity_percent": data["main"]["humidity"],
                "wind_speed": data["wind"]["speed"],
                "conditions": data["weather"][0]["description"],
            }

        return self._fetch_for_city(city, units, CURRENT_URL, build)

    def get_weather_forecast(self, city: str, units: str = "imperial") -> dict:
        """Geocode city, then return the 5-day forecast for the top match as daily
        summaries (local days), not the 40 raw 3-hour entries."""

        def build(data: dict) -> dict:
            return {"days": self.summarize_forecast(data["list"], data["city"]["timezone"])}

        return self._fetch_for_city(city, units, FORECAST_URL, build)

    def _fetch_for_city(self, city: str, units: str, url: str, build) -> dict:
        """Shared path for both tools: validate, geocode, fetch url for the top match,
        and turn its JSON into a result with build(). Every failure becomes a clean
        {"error": ...} result."""
        if not self.validate_city(city):
            return {"error": INVALID_LOCATION}
        try:
            matches = self._geocode(city.strip())
            if not matches:
                return {"error": LOCATION_NOT_FOUND}
            matches = self._narrow_matches(city, matches)
            place = matches[0]
            data = self._get_json(url, {"lat": place["lat"], "lon": place["lon"], "units": units})
            return {
                "location": self._place_name(place),
                **build(data),
                "units": UNIT_LABELS.get(units, UNIT_LABELS["imperial"]),
            }
        except _WeatherServiceError:
            return {"error": SERVICE_UNAVAILABLE}
        except (KeyError, IndexError, TypeError, ValueError, ZeroDivisionError) as exc:
            logger.warning("Unexpected OpenWeather response shape: %s", type(exc).__name__)
            return {"error": SERVICE_UNAVAILABLE}

    @staticmethod
    def summarize_forecast(entries: list, tz_offset_seconds: int) -> list:
        """Group 3-hour forecast entries into daily summaries in the city's local time.

        tz_offset_seconds is OpenWeather's city.timezone (shift from UTC in seconds).
        """
        local_tz = timezone(timedelta(seconds=tz_offset_seconds))
        by_day = {}
        for item in entries:
            local_date = datetime.fromtimestamp(item["dt"], tz=local_tz).date()
            by_day.setdefault(local_date, []).append(item)

        return [WeatherClient._summarize_day(day, by_day[day]) for day in sorted(by_day)]

    @staticmethod
    def _summarize_day(day, items: list) -> dict:
        winds = [item["wind"]["speed"] for item in items]
        conditions = Counter(item["weather"][0]["description"] for item in items)
        return {
            "date": day.isoformat(),
            "weekday": day.strftime("%A"),
            "high": round(max(item["main"]["temp_max"] for item in items), 1),
            "low": round(min(item["main"]["temp_min"] for item in items), 1),
            # Ties go to the condition seen first in the day.
            "condition": conditions.most_common(1)[0][0],
            "precip_chance_percent": round(max(item.get("pop", 0) for item in items) * 100),
            "avg_wind_speed": round(sum(winds) / len(winds), 1),
        }

    def _geocode(self, city: str) -> list:
        matches = self._get_json(GEOCODE_URL, {"q": city, "limit": Config.GEOCODE_MATCH_LIMIT})
        if not isinstance(matches, list):
            raise _WeatherServiceError
        return matches

    def _get_json(self, url: str, params: dict):
        """GET url with the key and timeout; any failure is logged (redacted) and re-raised
        as _WeatherServiceError so no raw exception text escapes this class."""
        try:
            response = self._session.get(
                url,
                params={**params, "appid": self._api_key},
                timeout=Config.HTTP_TIMEOUT_SECONDS,
            )
            response.raise_for_status()
            return response.json()
        except Exception as exc:
            logger.warning(
                "OpenWeather request failed (%s): %s",
                type(exc).__name__,
                self._redact(str(exc)),
            )
            raise _WeatherServiceError from None

    def _redact(self, text: str) -> str:
        """Remove the key from text: by pattern (any appid=... value, whatever its
        encoding) and by exact value (in case it appears outside a URL)."""
        text = _APPID_PATTERN.sub("appid=***", text)
        return text.replace(self._api_key, "***") if self._api_key else text

    @staticmethod
    def _narrow_matches(city: str, matches: list) -> list:
        """Keep only matches whose state or country agrees with every qualifier after
        the first comma ("Springfield, Missouri" -> Missouri). OpenWeather ignores a
        state name without a country, so this makes corrections work. Falls back to
        all matches if none agree."""
        qualifiers = [q.strip().casefold() for q in city.split(",")[1:] if q.strip()]

        def agrees(match: dict) -> bool:
            region = {str(match.get(k) or "").casefold() for k in ("state", "country")}
            return all(q in region for q in qualifiers)

        return [m for m in matches if agrees(m)] or matches

    @staticmethod
    def _place_name(place: dict) -> str:
        parts = [place.get("name"), place.get("state"), place.get("country")]
        return ", ".join(p for p in parts if p)

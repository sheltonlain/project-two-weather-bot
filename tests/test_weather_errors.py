import logging

import pytest
import requests

from tests.fakes import FAKE_KEY, GEOCODE_CHICAGO, FakeResponse, FakeSession, url_with_key
from weather_bot.weather_client import (
    CURRENT_URL,
    FORECAST_URL,
    GEOCODE_URL,
    SERVICE_UNAVAILABLE,
    WeatherClient,
)


def geocode_ok(url, params):
    return FakeResponse(200, GEOCODE_CHICAGO, url_with_key(url, params))


def raise_connection_error(url, params):
    raise requests.ConnectionError(f"Max retries exceeded with url: {url_with_key(url, params)}")


def raise_timeout(url, params):
    raise requests.Timeout(f"Read timed out. (url: {url_with_key(url, params)})")


def http_status(code):
    def handler(url, params):
        return FakeResponse(code, {"message": "boom"}, url_with_key(url, params))

    return handler


def raise_with_encoded_key(url, params):
    # Same key, percent-encoded: an exact-text replace would miss it.
    encoded = "".join(f"%{ord(c):02X}" if c == "-" else c for c in FAKE_KEY)
    raise requests.ConnectionError(f"Failed: {url}?q=Chicago&appid={encoded}&limit=5")


def malformed_json(url, params):
    return FakeResponse(200, ValueError(f"Bad JSON from {url_with_key(url, params)}"))


FAILURES = {
    "geocode connection error": {GEOCODE_URL: raise_connection_error},
    "geocode timeout": {GEOCODE_URL: raise_timeout},
    "geocode 401 bad key": {GEOCODE_URL: http_status(401)},
    "geocode error with url-encoded key": {GEOCODE_URL: raise_with_encoded_key},
    "weather 500": {GEOCODE_URL: geocode_ok, CURRENT_URL: http_status(500)},
    "weather connection error": {GEOCODE_URL: geocode_ok, CURRENT_URL: raise_connection_error},
    "weather malformed json": {GEOCODE_URL: geocode_ok, CURRENT_URL: malformed_json},
}

FORECAST_FAILURES = {
    "forecast 500": {GEOCODE_URL: geocode_ok, FORECAST_URL: http_status(500)},
    "forecast connection error": {GEOCODE_URL: geocode_ok, FORECAST_URL: raise_connection_error},
    "forecast missing timezone": {
        GEOCODE_URL: geocode_ok,
        FORECAST_URL: lambda url, params: FakeResponse(200, {"list": [], "city": {}}),
    },
}

CASES = [(routes, "get_current_weather") for routes in FAILURES.values()] + [
    (routes, "get_weather_forecast") for routes in FORECAST_FAILURES.values()
]
CASE_IDS = list(FAILURES) + list(FORECAST_FAILURES)


@pytest.mark.parametrize(("routes", "method"), CASES, ids=CASE_IDS)
def test_failures_become_clean_errors_without_key_or_url(routes, method, caplog):
    client = WeatherClient(FAKE_KEY, session=FakeSession(routes))

    with caplog.at_level(logging.DEBUG):
        result = getattr(client, method)("Chicago")

    assert result == {"error": SERVICE_UNAVAILABLE}
    assert FAKE_KEY not in str(result)
    assert "http" not in str(result).lower()
    # Real details go to the terminal log, but with the key redacted.
    assert caplog.records, "failure should be logged for the owner"
    assert FAKE_KEY not in caplog.text
    assert "secret" not in caplog.text  # catches the key in any encoding


def test_configure_logging_keeps_url_loggers_quiet_even_at_debug():
    from weather_bot.config import configure_logging

    configure_logging(level=logging.DEBUG)

    for name in ("urllib3", "requests", "httpx", "openai"):
        assert not logging.getLogger(name).isEnabledFor(logging.DEBUG)

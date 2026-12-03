"""LangChain tools wrapping WeatherClient.

Each tool takes only a location name. Units are fixed by the app when the tools
are built, so the model never chooses them.
"""

import json

from langchain_core.tools import tool

from weather_bot.weather_client import WeatherClient


def build_tools(client: WeatherClient, units: str = "imperial") -> list:
    @tool
    def get_current_weather(location: str) -> str:
        """Get current weather (temperature, feels-like, humidity, wind, conditions)
        for a city or place, e.g. "Chicago" or "Springfield, Missouri, US". Write any
        state or province name in full and add a country code."""
        return json.dumps(client.get_current_weather(location, units=units), ensure_ascii=False)

    @tool
    def get_weather_forecast(location: str) -> str:
        """Get the 5-day forecast for a city or place as daily summaries (date, weekday,
        high, low, main condition, max chance of precipitation, average wind). Use for
        questions about tomorrow, specific days, the weekend or this week. Write any
        state or province name in full and add a country code, e.g.
        "Springfield, Missouri, US"."""
        return json.dumps(client.get_weather_forecast(location, units=units), ensure_ascii=False)

    return [get_current_weather, get_weather_forecast]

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
        for a city or place, e.g. "Chicago" or "Springfield, Missouri, US"."""
        return json.dumps(client.get_current_weather(location, units=units), ensure_ascii=False)

    return [get_current_weather]

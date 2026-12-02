"""Streamlit chat UI. Thin layer: display, session state and error handling only."""

import logging
import traceback

import streamlit as st

from weather_bot.agent import WeatherAgent, create_chat_model
from weather_bot.config import Config, ConfigError, configure_logging
from weather_bot.tools import build_tools
from weather_bot.weather_client import WeatherClient

GENERIC_ERROR = "Something went wrong. Please try again."

configure_logging()
logger = logging.getLogger("weather_bot.app")

st.set_page_config(page_title="Weather bot", page_icon=":material/partly_cloudy_day:")
st.title("Weather bot")
st.caption(
    "Ask about current weather or the 5-day forecast, "
    'e.g. "What\'s the weather in Chicago?" or "Will it rain in Boston this week?"'
)

try:
    config = Config.load()
except ConfigError as exc:
    st.error(str(exc), title="Configuration error")
    st.stop()


@st.cache_resource
def build_agent(_config: Config) -> WeatherAgent:
    client = WeatherClient(_config.openweather_api_key)
    return WeatherAgent(create_chat_model(_config), build_tools(client, units="imperial"))


if "messages" not in st.session_state:
    st.session_state.messages = []

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

if prompt := st.chat_input(
    "Ask about the weather", max_chars=Config.MAX_MESSAGE_LENGTH, submit_mode="disable"
):
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        with st.spinner("Checking the weather…"):
            try:
                reply = build_agent(config).respond(prompt)
            except Exception:
                logger.error("Turn failed:\n%s", config.redact(traceback.format_exc()))
                reply = GENERIC_ERROR
        st.markdown(reply)

    st.session_state.messages.append({"role": "assistant", "content": reply})

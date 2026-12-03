"""Streamlit chat UI. Thin layer: display, session state and error handling only."""

import logging
import traceback

import streamlit as st

from weather_bot.config import Config, ConfigError, configure_logging
from weather_bot.pipeline import ChatPipeline, build_pipeline
from weather_bot.rate_limiter import DailyBudget, RateLimiter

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


# Units come only from this toggle; the model never chooses them.
UNIT_OPTIONS = {"°F": "imperial", "°C": "metric"}

with st.sidebar:
    unit_label = st.segmented_control(
        "Temperature units", list(UNIT_OPTIONS), default="°F", required=True
    )
units = UNIT_OPTIONS.get(unit_label, "imperial")


@st.cache_resource
def get_daily_budget() -> DailyBudget:
    """One app-wide budget shared by every session; a page refresh can't reset it."""
    return DailyBudget()


@st.cache_resource
def get_pipeline(_config: Config, units: str) -> ChatPipeline:
    """One shared pipeline per unit system, with the units baked into its tools."""
    return build_pipeline(_config, units, get_daily_budget())


if "messages" not in st.session_state:
    st.session_state.messages = []  # everything shown on screen
if "history" not in st.session_state:
    st.session_state.history = []  # (user, assistant) text of answered turns, for follow-ups
if "limiter" not in st.session_state:
    st.session_state.limiter = RateLimiter(get_daily_budget())  # per-tab message count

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
        # One slot holds the status and then the reply, so this message has the same
        # single element as when it's redrawn from history (no stale copy on rerun).
        slot = st.empty()
        status = slot.status(":shimmer[Thinking…]", type="compact")

        def show_status(text: str) -> None:
            status.update(label=f":shimmer[{text}]")

        try:
            # The pipeline runs every check and appends only answered turns to history.
            reply = get_pipeline(config, units).handle(
                prompt, st.session_state.limiter, st.session_state.history, on_status=show_status
            )
        except Exception:
            logger.error("Turn failed:\n%s", config.redact(traceback.format_exc()))
            reply = GENERIC_ERROR
        slot.markdown(reply)  # replaces the progress status with the answer

    st.session_state.messages.append({"role": "assistant", "content": reply})

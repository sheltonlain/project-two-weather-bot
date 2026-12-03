"""Streamlit chat UI. Thin layer: display, session state and error handling only."""

import logging
import traceback

import streamlit as st

from weather_bot.config import Config, ConfigError, configure_logging
from weather_bot.pipeline import ChatPipeline, build_pipeline
from weather_bot.rate_limiter import DailyBudget, RateLimiter

GENERIC_ERROR = "Something went wrong. Please try again."
APP_ICON = ":material/partly_cloudy_day:"
AVATARS = {"user": ":material/person:", "assistant": APP_ICON}

# Start-screen chips: label -> prompt. A chip goes through the same pipeline as typed input.
SUGGESTIONS = {
    ":orange[:material/sunny:] Weather in Chicago": "What's the weather in Chicago right now?",
    ":blue[:material/umbrella:] Rain in Boston this week?": "Will it rain in Boston this week?",
    ":violet[:material/air:] Windy in Denver tomorrow?": "How windy will it be in Denver tomorrow?",
    ":green[:material/calendar_month:] 5-day forecast for Seattle": (
        "What's the 5-day forecast for Seattle?"
    ),
}

configure_logging()
logger = logging.getLogger("weather_bot.app")

st.set_page_config(page_title="Weather bot", page_icon=APP_ICON)
st.title("Weather bot", icon=APP_ICON)
st.caption("Current conditions and 5-day forecasts for any city, powered by OpenWeather.")

try:
    config = Config.load()
except ConfigError as exc:
    st.error(str(exc), title="Configuration error")
    st.stop()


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


def new_chat() -> None:
    """Clear the conversation. The limiter is kept, so this can't reset the session limit."""
    st.session_state.messages = []
    st.session_state.history = []
    st.session_state.pop("suggestion", None)  # else the last picked chip would resend itself


# Units come only from this toggle; the model never chooses them.
UNIT_OPTIONS = {"°F": "imperial", "°C": "metric"}

with st.sidebar:
    st.button(
        "New chat",
        icon=":material/edit_square:",
        width="stretch",
        on_click=new_chat,
    )
    unit_label = st.segmented_control(
        "Temperature units", list(UNIT_OPTIONS), default="°F", required=True
    )
    st.subheader("What I can do", icon=":material/info:")
    st.markdown(
        "- :material/thermostat: Current weather for a city\n"
        "- :material/date_range: 5-day forecast\n\n"
        "I only answer weather questions."
    )
    remaining_slot = st.empty()  # filled at the end, after this run's message is counted
units = UNIT_OPTIONS.get(unit_label, "imperial")

for msg in st.session_state.messages:
    with st.chat_message(msg["role"], avatar=AVATARS[msg["role"]]):
        st.markdown(msg["content"])

prompt = st.chat_input(
    "Ask about the weather", max_chars=Config.MAX_MESSAGE_LENGTH, submit_mode="disable"
)

if not st.session_state.messages:
    suggestions = st.empty()
    picked = suggestions.pills(
        "Try asking", list(SUGGESTIONS), label_visibility="collapsed", key="suggestion"
    )
    if picked and not prompt:
        prompt = SUGGESTIONS[picked]
    if prompt:
        suggestions.empty()  # hide the chips before the first reply renders

if prompt:
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user", avatar=AVATARS["user"]):
        st.markdown(prompt)

    with st.chat_message("assistant", avatar=AVATARS["assistant"]):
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

remaining_slot.caption(
    f":material/chat: {st.session_state.limiter.messages_remaining} of "
    f"{Config.SESSION_MESSAGE_LIMIT} messages left this session"
)

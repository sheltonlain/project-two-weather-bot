"""WeatherAgent: the hand-written tool-calling loop."""

import json
import logging
from collections.abc import Callable, Sequence

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage

from weather_bot.config import Config
from weather_bot.weather_client import WeatherClient

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are Weather Bot. You answer questions about current weather conditions \
and the 5-day forecast for a place.

Rules:
- Always call a weather tool to get data before answering. Never answer from memory or from \
earlier numbers.
- Use get_current_weather for conditions right now. Use get_weather_forecast for tomorrow, \
specific days, the weekend or the coming week. Forecast days are in the place's local time; \
the first day listed is today there.
- Earlier messages are there only so you can understand follow-ups like "what about \
tomorrow?" or "and in Paris?". Reuse the place or timeframe from earlier when the new \
message leaves it out, but always call a tool again for fresh data.
- For practical questions (umbrella, what to wear, whether it's a good day for a run or \
other outdoor activity), fetch the data first and base your advice on it, mentioning the \
numbers that matter.
- Always state the exact resolved location the tool returned (for example \
"Springfield, Illinois, US") so the user can correct you if it's the wrong place.
- When the user names a state, province or country, pass it to the tool in full with a \
country code, like "Springfield, Missouri, US" (not "Springfield, MO").
- If a tool returns an error, briefly tell the user what went wrong (for example, that the \
location wasn't found) and suggest how to fix it.
- Keep answers short and in plain English, using the units the tool gave. For current \
weather include temperature, feels-like, humidity, wind and conditions. For forecasts \
summarize only the days the user asked about."""

TOOL_LIMIT_RESPONSE = (
    "Sorry, I couldn't finish looking that up. Please try asking again more simply, "
    'for example: "What\'s the weather in Chicago?"'
)

_TOOL_FAILED = json.dumps({"error": "Tool failed. Please try again."})
_UNKNOWN_TOOL = json.dumps({"error": "Unknown tool."})

_STATUS_ACTIONS = {
    "get_current_weather": "fetching current weather",
    "get_weather_forecast": "fetching forecast",
}


def create_chat_model(config: Config, max_tokens: int = Config.MAIN_MAX_OUTPUT_TOKENS):
    """Build the grok chat model with the output cap, timeout and no automatic retries."""
    from langchain_xai import ChatXAI

    return ChatXAI(
        model=Config.MODEL_NAME,
        xai_api_key=config.xai_api_key,
        max_tokens=max_tokens,
        timeout=Config.HTTP_TIMEOUT_SECONDS,
        max_retries=0,
    )


class WeatherAgent:
    def __init__(
        self,
        llm,
        tools: list,
        max_tool_rounds: int = Config.MAX_TOOL_ROUNDS,
        max_history_turns: int = Config.MAIN_HISTORY_TURNS,
    ):
        self._llm = llm.bind_tools(tools)
        self._tools = {t.name: t for t in tools}
        self._max_tool_rounds = max_tool_rounds
        self._max_history_turns = max_history_turns

    def respond(
        self,
        user_message: str,
        history: Sequence[tuple[str, str]] = (),
        on_status: Callable[[str], None] | None = None,
    ) -> str:
        """Run the tool loop for one message and return the final reply text.

        The model may run tools for at most max_tool_rounds rounds; it then gets one
        last call to answer. If it still asks for tools, a fixed reply is returned.
        """
        messages = [SystemMessage(SYSTEM_PROMPT)]
        recent = list(history)[-self._max_history_turns :] if self._max_history_turns else []
        for past_question, past_answer in recent:
            messages += [HumanMessage(past_question), AIMessage(past_answer)]
        messages.append(HumanMessage(user_message))

        for round_number in range(self._max_tool_rounds + 1):
            reply = self._llm.invoke(messages)
            if not reply.tool_calls:
                return reply.text
            if round_number == self._max_tool_rounds:
                break
            messages.append(reply)
            for call in reply.tool_calls:
                if on_status is not None:
                    on_status(self._status_text(call))
                messages.append(self._run_tool(call))

        logger.warning("Tool round cap (%d) reached; returning safe reply.", self._max_tool_rounds)
        return TOOL_LIMIT_RESPONSE

    @staticmethod
    def _status_text(call: dict) -> str:
        """A short progress line for the UI describing the tool call about to run.

        The location is model-generated, so it is shown only if it passes the same
        validation the weather client applies; otherwise a generic word is used.
        """
        action = _STATUS_ACTIONS.get(call["name"], "fetching weather")
        location = call["args"].get("location", "")
        if not WeatherClient.validate_city(location):
            location = "location"
        return f"Looking up {location.strip()}… {action}"

    def _run_tool(self, call: dict) -> ToolMessage:
        tool = self._tools.get(call["name"])
        if tool is None:
            logger.warning("Model requested unknown tool: %r", call["name"])
            return ToolMessage(_UNKNOWN_TOOL, tool_call_id=call["id"])
        try:
            content = tool.invoke(call["args"])
        except Exception as exc:  # tool args the model got wrong, etc.
            logger.warning("Tool %s failed: %s", call["name"], type(exc).__name__)
            content = _TOOL_FAILED
        return ToolMessage(content, tool_call_id=call["id"])

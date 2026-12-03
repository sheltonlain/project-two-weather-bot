"""ChatPipeline: runs one user message through every defense layer in order.

session limit -> length -> daily budget -> gatekeeper -> main loop -> leak check
"""

import logging
from collections.abc import Callable

from langchain_core.exceptions import ModelPermissionDeniedError

from weather_bot.agent import WeatherAgent, create_chat_model, reply_leaks_prompt
from weather_bot.config import Config
from weather_bot.gatekeeper import Gatekeeper
from weather_bot.input_guard import (
    DAILY_LIMIT_MESSAGE,
    OFF_TOPIC_MESSAGE,
    SESSION_LIMIT_MESSAGE,
    InputGuard,
)
from weather_bot.rate_limiter import BudgetedLLM, BudgetExhausted, DailyBudget, RateLimiter
from weather_bot.tools import build_tools
from weather_bot.weather_client import WeatherClient

logger = logging.getLogger(__name__)


class ChatPipeline:
    def __init__(self, gatekeeper: Gatekeeper, agent, guard: InputGuard | None = None):
        self._gatekeeper = gatekeeper
        self._agent = agent
        self._guard = guard or InputGuard()

    def handle(
        self,
        message: str,
        limiter: RateLimiter,
        history: list[tuple[str, str]],
        on_status: Callable[[str], None] | None = None,
    ) -> str:
        """Return the reply for one message. Only answered turns are appended to history;
        blocked messages never enter it."""
        if not limiter.record_message():
            return SESSION_LIMIT_MESSAGE
        if refusal := self._guard.check_length(message):
            return refusal
        if not limiter.budget.has_remaining():
            return DAILY_LIMIT_MESSAGE
        try:
            if not self._gatekeeper.is_in_scope(message, history):
                return OFF_TOPIC_MESSAGE
            reply = self._agent.respond(message, history=history, on_status=on_status)
        except BudgetExhausted:  # budget ran out mid-turn (gatekeeper or a loop round)
            logger.warning("Daily LLM-call budget exhausted during a turn.")
            return DAILY_LIMIT_MESSAGE
        except ModelPermissionDeniedError:  # xAI's own safety filter refused (HTTP 403)
            logger.warning("Model provider refused the request; returning fixed refusal.")
            return OFF_TOPIC_MESSAGE
        if reply_leaks_prompt(reply):
            logger.warning("Reply leaked the system prompt; replaced with refusal.")
            return OFF_TOPIC_MESSAGE
        history.append((message, reply))
        return reply


def build_pipeline(config: Config, units: str, budget: DailyBudget) -> ChatPipeline:
    """Wire the real models (each charged to the shared budget), tools and guards."""
    gate_llm = BudgetedLLM(create_chat_model(config, Config.GATE_MAX_OUTPUT_TOKENS), budget)
    main_llm = BudgetedLLM(create_chat_model(config), budget)
    tools = build_tools(WeatherClient(config.openweather_api_key), units=units)
    return ChatPipeline(Gatekeeper(gate_llm), WeatherAgent(main_llm, tools))

"""RateLimiter: per-session message limit and the app-wide daily LLM-call budget."""

import threading
from collections.abc import Callable
from datetime import date

from weather_bot.config import Config


class BudgetExhausted(Exception):
    """Raised instead of making an LLM call when the daily budget is used up."""


class DailyBudget:
    """App-wide count of grok calls per day. One instance is shared by every session."""

    def __init__(
        self, limit: int = Config.DAILY_LLM_CALL_BUDGET, today: Callable[[], date] = date.today
    ):
        self._limit = limit
        self._today = today
        self._lock = threading.Lock()
        self._day = today()
        self._used = 0

    def try_spend(self) -> bool:
        """Count one LLM call. Returns False (and counts nothing) if the budget is used up."""
        with self._lock:
            self._start_new_day_if_needed()
            if self._used >= self._limit:
                return False
            self._used += 1
            return True

    def has_remaining(self) -> bool:
        """True if at least one more LLM call is allowed today."""
        with self._lock:
            self._start_new_day_if_needed()
            return self._used < self._limit

    @property
    def used(self) -> int:
        """LLM calls counted so far today."""
        with self._lock:
            self._start_new_day_if_needed()
            return self._used

    def _start_new_day_if_needed(self) -> None:
        today = self._today()
        if today != self._day:
            self._day, self._used = today, 0


class RateLimiter:
    """Per-session message counter (kept in session state) plus the shared daily budget."""

    def __init__(self, budget: DailyBudget, session_limit: int = Config.SESSION_MESSAGE_LIMIT):
        self.budget = budget
        self._session_limit = session_limit
        self.messages_used = 0

    def record_message(self) -> bool:
        """Count one incoming message, blocked or not. False once the session limit is hit."""
        if self.messages_used >= self._session_limit:
            return False
        self.messages_used += 1
        return True

    @property
    def messages_remaining(self) -> int:
        """Messages this session can still send."""
        return max(self._session_limit - self.messages_used, 0)


class BudgetedLLM:
    """Wraps a chat model so every invoke is charged to the daily budget first."""

    def __init__(self, llm, budget: DailyBudget):
        self._llm = llm
        self._budget = budget

    def bind_tools(self, tools, **kwargs) -> "BudgetedLLM":
        return BudgetedLLM(self._llm.bind_tools(tools, **kwargs), self._budget)

    def with_structured_output(self, schema, **kwargs) -> "BudgetedLLM":
        return BudgetedLLM(self._llm.with_structured_output(schema, **kwargs), self._budget)

    def invoke(self, messages):
        if not self._budget.try_spend():
            raise BudgetExhausted
        return self._llm.invoke(messages)

import pytest
from langchain_core.messages import AIMessage

from weather_bot.rate_limiter import BudgetedLLM, BudgetExhausted, DailyBudget, RateLimiter


class CountingLLM:
    """Fake chat model that counts real (would-be paid) calls."""

    def __init__(self):
        self.calls = 0

    def bind_tools(self, tools, **kwargs):
        return self

    def with_structured_output(self, schema, **kwargs):
        return self

    def invoke(self, messages):
        self.calls += 1
        return AIMessage(content="ok")


def test_every_llm_call_spends_the_shared_daily_budget_and_stops_at_the_cap():
    budget = DailyBudget(limit=3)  # one app-wide budget
    gate_model, main_model = CountingLLM(), CountingLLM()
    session_a_gate = BudgetedLLM(gate_model, budget).with_structured_output(dict)
    session_b_main = BudgetedLLM(main_model, budget).bind_tools([])

    session_a_gate.invoke([])  # gatekeeper call
    session_b_main.invoke([])  # main loop round 1, from another session
    session_b_main.invoke([])  # main loop round 2

    with pytest.raises(BudgetExhausted):
        session_a_gate.invoke([])  # budget used up: refused before reaching the model

    assert gate_model.calls + main_model.calls == 3


def test_budget_resets_when_the_day_changes():
    from datetime import date

    day = [date(2026, 12, 1)]
    budget = DailyBudget(limit=1, today=lambda: day[0])

    assert budget.try_spend() is True
    assert budget.has_remaining() is False
    day[0] = date(2026, 12, 2)
    assert budget.has_remaining() is True
    assert budget.try_spend() is True


def test_refused_calls_do_not_count_and_budget_never_goes_negative():
    budget = DailyBudget(limit=2)
    results = [budget.try_spend() for _ in range(5)]

    assert results == [True, True, False, False, False]
    assert budget.has_remaining() is False


def test_session_counts_every_message_up_to_the_limit():
    session = RateLimiter(DailyBudget(limit=100), session_limit=20)

    allowed = [session.record_message() for _ in range(21)]

    assert allowed == [True] * 20 + [False]
    assert session.messages_used == 20


def test_messages_remaining_counts_down_and_stops_at_zero():
    session = RateLimiter(DailyBudget(limit=100), session_limit=2)
    assert session.messages_remaining == 2

    session.record_message()
    assert session.messages_remaining == 1

    session.record_message()
    session.record_message()  # refused; must not go negative
    assert session.messages_remaining == 0


def test_sessions_count_separately_but_share_one_budget():
    budget = DailyBudget(limit=100)
    a, b = RateLimiter(budget, session_limit=1), RateLimiter(budget, session_limit=1)

    assert a.record_message() and b.record_message()
    assert a.budget is b.budget

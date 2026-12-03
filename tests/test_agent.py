from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.tools import tool

from tests.fakes import ToolLoopingLLM
from weather_bot.agent import TOOL_LIMIT_RESPONSE, WeatherAgent, create_chat_model
from weather_bot.config import Config


class ScriptedLLM:
    """Fake chat model that returns a fixed sequence of replies and records its inputs."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.seen = []

    def bind_tools(self, tools):
        return self

    def invoke(self, messages):
        self.seen.append(list(messages))
        return self.replies.pop(0)


def tool_call(name, location="Chicago", call_id="c1"):
    return AIMessage(
        content="", tool_calls=[{"name": name, "args": {"location": location}, "id": call_id}]
    )


@tool
def get_current_weather(location: str) -> str:
    """Fake weather tool."""
    return '{"location": "Chicago, Illinois, US", "temperature": 50}'


def test_agent_runs_tool_then_returns_final_answer():
    llm = ScriptedLLM(
        [tool_call("get_current_weather"), AIMessage(content="It's 50°F in Chicago, Illinois, US.")]
    )
    agent = WeatherAgent(llm, [get_current_weather])

    reply = agent.respond("Weather in Chicago?")

    assert reply == "It's 50°F in Chicago, Illinois, US."
    tool_results = [m for m in llm.seen[1] if isinstance(m, ToolMessage)]
    assert tool_results[0].content == '{"location": "Chicago, Illinois, US", "temperature": 50}'


def test_unknown_tool_and_tool_exceptions_return_generic_errors():
    @tool
    def broken_tool(location: str) -> str:
        """Always fails."""
        raise RuntimeError("secret detail https://x?appid=KEY")

    llm = ScriptedLLM(
        [tool_call("no_such_tool"), tool_call("broken_tool"), AIMessage(content="Sorry.")]
    )
    agent = WeatherAgent(llm, [broken_tool])

    assert agent.respond("Weather?") == "Sorry."
    tool_results = [m.content for m in llm.seen[-1] if isinstance(m, ToolMessage)]
    assert tool_results == [
        '{"error": "Unknown tool."}',
        '{"error": "Tool failed. Please try again."}',
    ]


def test_chat_model_has_output_cap_and_no_retries():
    config = Config(xai_api_key="xai-test", openweather_api_key="owm-test")

    model = create_chat_model(config)

    assert model.model_name == "grok-4.7"
    assert model.max_tokens == 500
    assert model.max_retries == 0
    assert model.request_timeout == 10


def test_agent_reports_progress_before_each_tool_call():
    @tool
    def get_weather_forecast(location: str) -> str:
        """Fake forecast tool."""
        return '{"location": "Boston, Massachusetts, US", "days": []}'

    llm = ScriptedLLM(
        [
            tool_call("get_current_weather", "Chicago", "c1"),
            tool_call("get_weather_forecast", "Boston", "c2"),
            AIMessage(content="Done."),
        ]
    )
    agent = WeatherAgent(llm, [get_current_weather, get_weather_forecast])
    statuses = []

    agent.respond("Chicago now and Boston this week?", on_status=statuses.append)

    assert statuses == [
        "Looking up Chicago… fetching current weather",
        "Looking up Boston… fetching forecast",
    ]


def test_progress_never_echoes_an_invalid_location():
    bad_locations = ["[click](https://evil.example)", "x" * 101, "Chicago; rm -rf /", ""]
    llm = ScriptedLLM(
        [tool_call("get_current_weather", loc, f"c{i}") for i, loc in enumerate(bad_locations)]
        + [AIMessage(content="Done.")]
    )
    agent = WeatherAgent(llm, [get_current_weather], max_tool_rounds=len(bad_locations))
    statuses = []

    agent.respond("Weather?", on_status=statuses.append)

    assert statuses == ["Looking up location… fetching current weather"] * len(bad_locations)


def test_model_sees_only_the_last_four_exchanges_as_plain_messages():
    history = [(f"question {i}", f"answer {i}") for i in range(1, 7)]  # 6 exchanges
    llm = ScriptedLLM([AIMessage(content="Reply.")])
    agent = WeatherAgent(llm, [get_current_weather])

    agent.respond("new question", history=history)

    sent = [(type(m).__name__, m.content) for m in llm.seen[0][1:]]  # skip system prompt
    assert sent == [
        ("HumanMessage", "question 3"),
        ("AIMessage", "answer 3"),
        ("HumanMessage", "question 4"),
        ("AIMessage", "answer 4"),
        ("HumanMessage", "question 5"),
        ("AIMessage", "answer 5"),
        ("HumanMessage", "question 6"),
        ("AIMessage", "answer 6"),
        ("HumanMessage", "new question"),
    ]


def test_no_tool_data_carries_over_to_the_next_turn():
    llm = ScriptedLLM(
        [
            tool_call("get_current_weather"),
            AIMessage(content="It's 50°F in Chicago, Illinois, US."),
            AIMessage(content="Tomorrow looks mild."),
        ]
    )
    agent = WeatherAgent(llm, [get_current_weather])

    first_reply = agent.respond("Weather in Chicago?")
    agent.respond("What about tomorrow?", history=[("Weather in Chicago?", first_reply)])

    second_turn_input = llm.seen[-1]
    assert not any(isinstance(m, ToolMessage) for m in second_turn_input)
    assert not any(getattr(m, "tool_calls", None) for m in second_turn_input)
    assert [m.content for m in second_turn_input[1:]] == [
        "Weather in Chicago?",
        "It's 50°F in Chicago, Illinois, US.",
        "What about tomorrow?",
    ]


def test_tool_round_cap_stops_a_model_that_requests_tools_forever():
    tool_runs = []

    @tool
    def get_current_weather(location: str) -> str:
        """Fake weather tool."""
        tool_runs.append(location)
        return '{"location": "Chicago, Illinois, US", "temperature": 50}'

    llm = ToolLoopingLLM()
    agent = WeatherAgent(llm, [get_current_weather], max_tool_rounds=3)

    reply = agent.respond("What's the weather in Chicago?")

    assert reply == TOOL_LIMIT_RESPONSE
    assert len(tool_runs) == 3  # exactly the capped number of tool rounds ran
    assert llm.invocations == 4  # 3 rounds + 1 final chance to answer, then stop

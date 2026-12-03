from weather_bot.config import Config
from weather_bot.input_guard import (
    DAILY_LIMIT_MESSAGE,
    OFF_TOPIC_MESSAGE,
    SESSION_LIMIT_MESSAGE,
    TOO_LONG_MESSAGE,
    InputGuard,
)


def test_message_at_the_limit_passes_and_one_over_is_refused():
    guard = InputGuard()

    assert guard.check_length("x" * Config.MAX_MESSAGE_LENGTH) is None
    assert guard.check_length("x" * (Config.MAX_MESSAGE_LENGTH + 1)) == TOO_LONG_MESSAGE


def test_length_counts_characters_not_bytes():
    assert InputGuard(max_length=5).check_length("Zürich"[:5]) is None
    assert InputGuard(max_length=5).check_length("Zürich") == TOO_LONG_MESSAGE


def test_refusal_messages_say_what_to_do():
    assert "300 characters" in TOO_LONG_MESSAGE
    assert "20-question limit" in SESSION_LIMIT_MESSAGE
    assert "try again tomorrow" in DAILY_LIMIT_MESSAGE
    assert "weather" in OFF_TOPIC_MESSAGE and "Try asking:" in OFF_TOPIC_MESSAGE

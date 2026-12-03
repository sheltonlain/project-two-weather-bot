"""InputGuard: the message length check and the fixed refusal messages.

Every refusal is fixed text written here, so blocked requests cost no main-model call
and the model can never be talked into partially fulfilling them.
"""

from weather_bot.config import Config

TOO_LONG_MESSAGE = (
    f"Please keep your question under {Config.MAX_MESSAGE_LENGTH} characters and try again."
)
OFF_TOPIC_MESSAGE = (
    "I can only help with the weather: current conditions or the 5-day forecast for a "
    "place, plus practical advice like whether to bring an umbrella or a jacket. "
    'Try asking: "Will it rain in Boston this week?"'
)
SESSION_LIMIT_MESSAGE = (
    f"You've reached the {Config.SESSION_MESSAGE_LIMIT}-question limit for this session."
)
DAILY_LIMIT_MESSAGE = (
    "Weather Bot has reached its usage limit for today. Please try again tomorrow."
)


class InputGuard:
    def __init__(self, max_length: int = Config.MAX_MESSAGE_LENGTH):
        self._max_length = max_length

    def check_length(self, message: str) -> str | None:
        """Return the fixed refusal if the message is too long, else None."""
        return TOO_LONG_MESSAGE if len(message) > self._max_length else None

"""Manual check (small real cost): how does max_tokens interact with grok reasoning?

Run from the project root:  python -m scripts.check_reasoning_tokens

Makes 3 grok calls and prints token usage:
1-2. A one-word question at the gatekeeper and main caps. If the small-cap call
     returns empty text while reporting reasoning tokens, reasoning counts toward
     the cap and the gatekeeper cap (Phase 6) needs adjusting.
3.   A request for a long answer at the gatekeeper cap. Expect finish_reason
     "length" and cut-off text, proving the cap truncates visible output.

Finding (2026-12-01): reasoning tokens do NOT count toward max_tokens. A 20-token
cap still returned a complete one-word answer (~70 reasoning tokens billed), and
the long request stopped at exactly 20 visible tokens (finish_reason "length")
after 191 reasoning tokens. So max_tokens caps visible output only; reasoning
spend is bounded by the tool-round cap and the daily call budget, not max_tokens.
"""

from weather_bot.agent import create_chat_model
from weather_bot.config import Config, configure_logging

SHORT_QUESTION = "Reply with exactly one word: is Chicago in the United States?"
LONG_REQUEST = "Describe the city of Chicago in about 300 words."

CHECKS = [
    (Config.GATE_MAX_OUTPUT_TOKENS, SHORT_QUESTION),
    (Config.MAIN_MAX_OUTPUT_TOKENS, SHORT_QUESTION),
    (Config.GATE_MAX_OUTPUT_TOKENS, LONG_REQUEST),
]


def main() -> None:
    configure_logging()
    config = Config.load()
    for cap, question in CHECKS:
        reply = create_chat_model(config, max_tokens=cap).invoke(question)
        usage = reply.usage_metadata or {}
        details = usage.get("output_token_details", {})
        finish = reply.response_metadata.get("finish_reason")
        print(f"\nmax_tokens={cap}  question={question!r}")
        print(f"  reply text      : {reply.text!r}")
        print(f"  finish_reason   : {finish}")
        print(f"  output_tokens   : {usage.get('output_tokens')}")
        print(f"  reasoning tokens: {details.get('reasoning', 'not reported')}")


if __name__ == "__main__":
    main()

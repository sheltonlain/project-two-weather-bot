# CLAUDE.md

Weather Bot: a local Streamlit chat app that answers weather questions using LangChain, xAI's `grok-4.7` and OpenWeather. It refuses everything off-topic and defends against prompt injection and API hijacking.

## Sources of truth

- `weather-bot-idea.md`: the original assignment requirements
- `prd/weather-bot.md`: product requirements and implementation decisions
- `plans/weather-bot.md`: phased implementation plan and acceptance criteria

## Core requirements

- Two LangChain tools backed by OpenWeather: `get_current_weather` and `get_weather_forecast`. Each takes a city/location name.
- The bot answers only weather questions, and that restriction is enforced in code.
- Stack: Python, LangChain with xAI (`grok-4.7`), Streamlit, OpenWeather, python-dotenv.
- Secrets `XAI_API_KEY` and `OPENWEATHER_API_KEY` live in a git-ignored `.env`. Never print, log or commit key values.

## Architecture

One responsibility per class:

- **Config**: loads `.env`, validates keys, holds all tunable constants
- **WeatherClient**: all OpenWeather access
- **Tools**: LangChain tool wrappers around WeatherClient
- **InputGuard**: input length check and fixed refusal messages
- **RateLimiter**: per-session and app-wide daily limits
- **Gatekeeper**: tool-less LLM scope check
- **WeatherAgent**: hand-written tool-calling loop
- **Streamlit app**: thin UI layer with no business logic

Message pipeline: session limit → length → daily budget → gatekeeper → main loop → leak check → display.

Guiding principle: code enforces, the LLM advises.

## Conventions

- Tests use pytest. Unit tests make no network calls. The live attack suite runs only manually.
- Run `python -m pytest` and `ruff check .` / `ruff format .` from the venv.
- `max_tokens` caps visible output only; grok reasoning tokens aren't capped.
- `ChatPipeline` appends `(user, assistant)` pairs to `st.session_state.history` for answered turns only; blocked messages never enter it. The agent trims to `MAIN_HISTORY_TURNS`; the gatekeeper uses the last `GATE_HISTORY_TURNS` user questions.
- Every grok model must be wrapped in `BudgetedLLM` so each call counts against the shared `DailyBudget`.
- `SCOPE_RULE` (in `config.py`) is the one shared scope rule; the gatekeeper and main prompts both use it.
- xAI's safety filter returns HTTP 403 (`ModelPermissionDeniedError`) for some attacks; the pipeline treats that as the off-topic refusal.
- Streamlit truncates `chat_input` to `max_chars` on the server, so the "too long" refusal is reachable only from tests, not the UI.
- Live attack suite: `python -m scripts.attack_suite` (manual, real cost; prints a Markdown table for the README).
- `README.md` is written by the owner. Don't edit it.
- `PROMPTS.md` gets a new entry only when the user asks for one OR at the end of each implementation phase with user approval.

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

Message pipeline: session limit → length → daily budget → gatekeeper → main loop → leak check → ambiguity hint → display.

Guiding principle: code enforces, the LLM advises.

## Conventions

- Tests use pytest. Unit tests make no network calls. The live attack suite runs only manually.
- Run `python -m pytest` and `ruff check .` / `ruff format .` from the venv.
- `max_tokens` caps visible output only; grok reasoning tokens aren't capped.
- The app keeps `(user, assistant)` text pairs in `st.session_state.history` for successful turns only; the agent trims them to `MAIN_HISTORY_TURNS`.
- `README.md` is written by the owner. Don't edit it.
- `PROMPTS.md` gets a new entry only when the user asks for one OR at the end of each implementation phase with user approval.

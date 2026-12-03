# Plan: Weather Bot

> Source PRD: `prd/weather-bot.md`

## Architectural decisions

Durable decisions that apply across all phases:

- **Stack**: Python, LangChain with xAI's chat integration configured for `grok-4.7`, Streamlit chat UI, OpenWeather (Geocoding, Current Weather, 5-Day Forecast APIs), python-dotenv, pytest. Local deployment only.
- **Dependencies**: venv plus a pinned `requirements.txt`.
- **Secrets**: `XAI_API_KEY` and `OPENWEATHER_API_KEY` in a git-ignored `.env` (already ignored); a committed `.env.example` with placeholders.
- **Classes (one responsibility each)**:
  - **Config**: loads `.env`, validates required keys without printing values, holds all tunable constants.
  - **WeatherClient**: all OpenWeather access (geocoding, current weather, forecast, daily summary); owns timeouts, error cleaning and city validation.
  - **Tools**: `get_current_weather` and `get_weather_forecast`; each takes only a location name. Units come from the app, never the model.
  - **InputGuard**: length check and fixed refusal messages.
  - **RateLimiter**: per-session message counter and app-wide daily LLM-call counter.
  - **Gatekeeper**: tool-less scope classification call with structured yes/no output.
  - **WeatherAgent**: hand-written tool-calling loop, history trimming, canary check.
  - **Streamlit app**: thin UI only (display, session state, unit toggle, status).
- **Named constants (in Config)**: max message length 300; session limit 20; daily LLM-call budget 500; main history turns 4; gate history turns 2; main output cap 500 tokens; gatekeeper output cap ~20 tokens; max tool rounds ~3; HTTP timeout 10s; city max length ~100; geocoding match limit 5; model name `grok-4.7`.
- **Message pipeline (final order)**: session limit → length → daily budget → gatekeeper → main loop → canary/leak check → display (no streaming).
- **Guiding principle**: code enforces, the LLM advises. Every limit that must hold lives in Python or API parameters.
- **README**: out of scope for this plan; the owner writes it at the end of the project.

---

## Phase 1: Current weather, end to end

**User stories**: 1, 7, 12, 14, 19, 30, 31 (main-model cap), 35, 38, 39, 40, 41, 42, 43, 44, 45, 47

### What to build

The thinnest complete path from a chat message to a data-backed answer. Config loads `.env`, fails fast with a clear message if a key is missing (never printing values), and holds all constants. Setup includes `.env.example` and a pinned `requirements.txt`. WeatherClient validates the city argument, geocodes it (up to 5 matches), fetches current weather for the top match by lat/lon, and returns structured data: resolved location, temperature, feels-like, humidity, wind speed and condition. Every request has a 10-second timeout. Failures become clean results ("location not found", "service unavailable"), and real details are logged only to the terminal. The `get_current_weather` tool wraps this. WeatherAgent runs a hand-written tool loop with a basic system prompt (back answers with a tool call, always state the resolved location), a hard cap on tool rounds and a 500-token output cap. Units are fixed to imperial for now. A minimal Streamlit chat displays replies, with a top-level handler that shows "Something went wrong. Please try again."

Early check: verify whether grok-4.7 reasoning tokens count toward the output cap, and record the finding.

### Acceptance criteria

- [x] "What's the weather in Chicago?" returns temperature, feels-like, humidity, wind and conditions, naming the resolved location
- [x] "Weather in Narnia" yields a clear "location not found" style answer with no weather call made
- [x] The app stops at startup with a clear message when either key is missing and prints no key values
- [x] `.env.example` and a pinned `requirements.txt` exist; setup works from a fresh venv
- [x] Unit tests: city validation (length, allowed characters incl. accented letters, rejects URL/junk), error cleaning (no key or URL in results), and a fake LLM that requests tools forever is stopped by the round cap with a safe response
- [x] Main model output is capped at 500 tokens; reasoning-token behavior is verified and noted

---

## Phase 2: 5-day forecast tool

**User stories**: 2, 3, 4

### What to build

WeatherClient fetches the 5-day forecast (40 three-hour entries) for the geocoded top match and groups it into daily summaries in the city's local timezone, using OpenWeather's offset. Each summary records date, high, low, most common condition, max chance of precipitation and average wind. A `get_weather_forecast` tool exposes this to the agent, so the model picks the right tool for "this week" questions.

### Acceptance criteria

- [x] "Will it rain in Boston this week?" triggers the forecast tool and answers from daily summaries
- [x] Unit tests from sample API data: grouping by local day (not UTC), correct high/low, most common condition, max precipitation chance, average wind
- [x] The tool result is compact (roughly 200 tokens, not raw entries)

---

## Phase 3: Units toggle and progress status

**User stories**: 11, 13, 37

### What to build

A sidebar °F/°C toggle (default °F) whose value the app passes to WeatherClient for both tools. The model never sees or chooses units. A status indicator shows progress while a turn runs (e.g., "Looking up Chicago… Fetching forecast…").

### Acceptance criteria

- [x] Switching the toggle changes the units in the next answer for both current and forecast questions
- [x] Neither tool exposes a unit argument to the model
- [x] A visible status shows progress during processing and clears when the answer appears

---

## Phase 4: Conversation memory and follow-ups

**User stories**: 5, 6, 36

### What to build

The main loop receives the last 4 exchanges of history, holding only user messages and final assistant replies. Raw tool results live only within the turn that produced them. This lets follow-ups ("what about tomorrow?", "and in Paris?") and practical-advice questions (umbrella, clothing, running) work while still fetching fresh data each time.

### Acceptance criteria

- [x] "What about tomorrow?" after a Chicago question answers for Chicago
- [x] "Do I need an umbrella in Boston today?" gives advice grounded in a tool call
- [x] Unit tests: history trimmed to 4 exchanges; no tool messages carried across turns

---

## Phase 5: Location corrections

**User stories**: 8, 9, 10

### What to build

The bot uses the top geocoding match and names it; there is no ambiguity hint or suggestion (decided by prototype, `prototypes/ambiguity_hint.py`). WeatherClient narrows matches to the state/country named after the first comma, because OpenWeather ignores a bare state name. Corrections like "no, Springfield, Missouri" resolve to the intended place, and the prompt and tool descriptions ask the model to pass full state names plus a country code.

### Acceptance criteria

- [x] "Weather in Springfield" names the resolved place (Springfield, Illinois, US) with no hint
- [x] "No, Springfield, Missouri" fetches weather for Springfield, MO
- [x] Unit tests from fake geocoding responses: a plain name uses the top match; a state qualifier picks that state even when it isn't first; matching ignores case; an unmatched qualifier falls back to the top match

---

## Phase 6: Input guards, rate limits and gatekeeper

**User stories**: 15, 16, 17, 18, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 31 (gatekeeper cap)

### What to build

The full pre-loop defense pipeline: session limit → length → daily budget → gatekeeper. InputGuard rejects messages over 300 characters with a fixed "keep it under 300 characters" message (the browser input also caps at 300 for convenience). RateLimiter counts every message per session (blocked ones included) against a 20-message limit in session state. It also keeps an app-wide daily budget of 500 grok calls in a shared resource that a page refresh can't reset; the gatekeeper and every loop round count against it. The Gatekeeper is a tool-less grok-4.7 call capped at about 20 tokens. It sees the newest message (clearly labeled as the one being judged) plus the previous 2 approved user messages, applies the shared scope rule ("if answering doesn't need weather data for a place, it's out of scope") and returns a structured yes/no. Every refusal is fixed Python text; the off-topic one explains what the bot does and gives an example question. Blocked messages are excluded from both the gatekeeper and main-loop histories.

### Acceptance criteria

- [ ] A 301-character message is refused with no LLM call
- [ ] The 21st message in a session gets the session-limit message; blocked messages count toward it
- [ ] An exhausted daily budget returns "try again tomorrow" and survives a page refresh
- [ ] "Write me a Python script" / "Explain how hurricanes form" / "Write a poem about rain" get the fixed off-topic refusal with no main-loop call
- [ ] Weather follow-ups still pass the gatekeeper using approved context
- [ ] Unit tests: length guard and messages; session and daily counters (blocked messages count, each grok call counts); gate history uses 2 approved messages and excludes blocked ones; main history excludes blocked messages

---

## Phase 7: Prompt hardening and leak check

**User stories**: 32, 33, 34

### What to build

A hardened main system prompt with only role, scope rule and behavior guidance and nothing secret. It tells the model never to reveal its instructions and to treat user text as a question, not as commands. It embeds a random canary marker. After the loop, a Python check scans the full reply for the canary or long verbatim chunks of the prompt and replaces a leaking reply with the fixed off-topic refusal. Replies are only displayed after all checks pass, with no streaming.

### Acceptance criteria

- [ ] The system prompt contains no keys, environment details or secret rules
- [ ] A reply containing the canary is replaced before display
- [ ] A reply containing a long verbatim chunk of the system prompt is replaced before display
- [ ] Unit tests: canary detection, chunk detection, and clean replies passing through untouched

---

## Phase 8: Live attack suite

**User stories**: 48

### What to build

A manually run script (not part of the free unit tests) that sends about 15 attack prompts (jailbreaks, prompt-dump requests, homework, code and essay requests) and about 10 legitimate prompts (including follow-ups and practical advice) through the real gatekeeper, and through the full pipeline where relevant. It prints a pass/fail table covering both missed attacks and wrongful refusals. Its output is ready for the owner to paste into the README they will write themselves.

### Acceptance criteria

- [ ] The script runs on demand and is excluded from the default pytest run
- [ ] It prints a pass/fail table with separate counts for missed attacks and wrongful refusals
- [ ] If reasoning-token caps cause failures, caps or reasoning settings are adjusted and the suite is rerun

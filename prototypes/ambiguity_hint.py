"""THROWAWAY PROTOTYPE: compare ambiguity-hint rules and how the hint looks in chat.

Run:  streamlit run prototypes/ambiguity_hint.py
No API calls: geocoding results below were captured from OpenWeather on 2026-12-02.

DECISION (2026-12-02): none of these. No ambiguity flag, hint or suggestions. Under the
PRD rule nearly every big city has a namesake abroad (Chicago -> ZA, ZW...), so the hint
would be noise. The bot uses the top match and always names it; the user corrects it with
a state/country ("No, Springfield, Missouri"), which WeatherClient narrows to the named
state/country because OpenWeather ignores a bare state name.
"""

import streamlit as st

st.set_page_config(page_title="Prototype: ambiguity hint", page_icon=":material/science:")

# ── Real geocoding results (name, state, country), top match first ─────────────
GEOCODE = {
    "Springfield": [
        ("Springfield", "Illinois", "US"),
        ("Springfield", "Massachusetts", "US"),
        ("Springfield", "Missouri", "US"),
        ("Springfield", "Ohio", "US"),
        ("Springfield", "Oregon", "US"),
    ],
    "Springfield, Missouri": [("Springfield", "Missouri", "US")],  # after narrowing
    "Chicago": [
        ("Chicago", "Illinois", "US"),
        ("Chicago", "Western Cape", "ZA"),
        ("Chicago", "Midlands Province", "ZW"),
        ("Chicago", "Suchitepéquez", "GT"),
        ("chicago", "Mombasa County", "KE"),
    ],
    "Boston": [
        ("Boston", "Massachusetts", "US"),
        ("Boston", "England", "GB"),
        ("Boston", "Texas", "US"),
        ("Boston", "Georgia", "US"),
        ("Town of Boston", "New York", "US"),
    ],
    "Paris": [
        ("Paris", "Ile-de-France", "FR"),
        ("Paris", "Ile-de-France", "FR"),
        ("Paris", "Texas", "US"),
        ("Paris", "Kentucky", "US"),
        ("Paris", "Ile-de-France", "FR"),
    ],
    "Reykjavik": [("Reykjavik", None, "IS")],
}

CONVERSATION = [
    ("What's the weather in Springfield?", "Springfield", "It's 38°F and overcast"),
    ("No, Springfield, Missouri", "Springfield, Missouri", "It's 45°F with light rain"),
    ("And in Chicago?", "Chicago", "It's 31°F with a light breeze"),
    ("How about Boston?", "Boston", "It's 36°F and clear"),
    ("Weather in Paris?", "Paris", "It's 47°F and cloudy"),
    ("And Reykjavik?", "Reykjavik", "It's 29°F with snow showers"),
]


def label(m):
    return ", ".join(p for p in m if p)


def same_name_others(matches):
    top = matches[0]
    return [m for m in matches[1:] if m[0].casefold() == top[0].casefold() and m[1:] != top[1:]]


def distinct(places):
    seen = []
    for p in places:
        if p not in seen:
            seen.append(p)
    return seen


# ── Rules ──────────────────────────────────────────────────────────────────────
def rule_prd(matches):
    return bool(same_name_others(matches))


def rule_same_country(matches):
    top = matches[0]
    return any(m[2] == top[2] for m in same_name_others(matches))


# ── Hint renderers (each draws inside the assistant message) ───────────────────
def hint_footnote(query, matches):
    name = matches[0][0]
    st.markdown(
        f"_Showing weather for {label(matches[0])}. Other places share this name. "
        f"If you meant a different one, ask again with the state and country, like "
        f'"{name}, State, Country"._'
    )


def hint_tiered(query, matches):
    top = matches[0]
    others = distinct(same_name_others(matches))
    domestic = [m for m in others if m[2] == top[2]]
    if domestic:
        hint_footnote(query, matches)
    else:
        countries = ", ".join(distinct(m[2] for m in others))
        st.caption(f":material/info: Also a {top[0]} in {countries}. Add a country to switch.")


def hint_pills(query, matches):
    others = distinct(same_name_others(matches))[:3]
    st.caption(f"Showing {label(matches[0])}. Did you mean:")
    st.pills(
        "Did you mean",
        [label(m) for m in others],
        label_visibility="collapsed",
        key=f"pills_{query}",
    )


VARIANTS = {
    "A": (
        "PRD rule, footnote",
        rule_prd,
        hint_footnote,
        "Any same-name match in another state or country. Fixed italic footnote (built).",
    ),
    "B": (
        "Same country only, footnote",
        rule_same_country,
        hint_footnote,
        "Only same-name matches in the same country but a different state. Same footnote.",
    ),
    "C": (
        "PRD rule, tiered",
        rule_prd,
        hint_tiered,
        "Domestic namesakes get the full footnote; foreign-only namesakes get a quiet "
        "one-line caption naming the countries.",
    ),
    "D": (
        "PRD rule, 'did you mean' pills",
        rule_prd,
        hint_pills,
        "Shows up to 3 alternatives as clickable pills that would send the corrected "
        "question. Needs the client to return alternatives; edges toward the "
        "clarification flow the PRD puts out of scope.",
    ),
}
KEYS = list(VARIANTS)

# ── Switcher (visually separate, in the sidebar) ───────────────────────────────
st.session_state.setdefault("variant", "A")


def step(delta):
    i = KEYS.index(st.session_state.variant)
    st.session_state.variant = KEYS[(i + delta) % len(KEYS)]


with st.sidebar:
    st.caption(":material/science: Prototype switcher")
    with st.container(horizontal=True, vertical_alignment="center"):
        st.button("", icon=":material/arrow_back:", on_click=step, args=(-1,), key="prev")
        st.segmented_control(
            "Variant",
            KEYS,
            key="variant",
            bind="query-params",
            required=True,
            label_visibility="collapsed",
        )
        st.button("", icon=":material/arrow_forward:", on_click=step, args=(1,), key="next")
    key = st.session_state.variant
    name, rule, render_hint, desc = VARIANTS[key]
    st.markdown(f"**{key}: {name}**")
    st.caption(desc)

# ── The chat, as the real app would show it ────────────────────────────────────
st.title("Weather bot")
st.caption(f"Prototype variant {key}: {name}")

state_rows = []
for question, query, weather in CONVERSATION:
    matches = GEOCODE[query]
    flagged = rule(matches)
    others = distinct(label(m) for m in same_name_others(matches))
    state_rows.append(
        {
            "query": query,
            "resolved": label(matches[0]),
            "hint shown": flagged,
            "same-name places elsewhere": ", ".join(others) or "none",
        }
    )
    with st.chat_message("user"):
        st.markdown(question)
    with st.chat_message("assistant"):
        st.markdown(f"{weather} in {label(matches[0])}.")
        if flagged:
            render_hint(query, matches)

st.chat_input("Ask about the weather", disabled=True)

# ── State panel ────────────────────────────────────────────────────────────────
with st.sidebar:
    st.divider()
    shown = sum(r["hint shown"] for r in state_rows)
    st.caption(f"Hints shown: {shown} of {len(state_rows)} answers")
    st.dataframe(state_rows, hide_index=True)

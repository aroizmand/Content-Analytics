"""User preferences edited in Settings > Preferences (stored in app_state).

The packaged app ignores .env, so anything a user should be able to change lives here.
The .env/config value is only the default.
"""
from .config import AI_MONTHLY_BUDGET_USD
from .db import get_state, set_state

# key -> (default, min, max, cast); for str settings min/max are the allowed length
PREFS = {
    "channel_name": ("", 0, 60, str),  # shown in the header, window title, game character and media kit
    "ai_monthly_budget_usd": (AI_MONTHLY_BUDGET_USD, 0.0, 100.0, float),
    "weekly_content_hours": (9.0, 1.0, 80.0, float),  # time per week the monthly review's actions must fit in
}


def get(key: str):
    default, lo, hi, cast = PREFS[key]
    try:
        return cast(get_state(key, default))
    except (TypeError, ValueError):
        return default


def all_prefs() -> dict:
    return {k: get(k) for k in PREFS}


def save(values: dict) -> dict:
    for key, value in values.items():
        if key not in PREFS:
            raise ValueError(f"Unknown setting: {key}")
        _, lo, hi, cast = PREFS[key]
        if cast is str:
            if not isinstance(value, str) or len(value.strip()) > hi:
                raise ValueError(f"{key} must be text of at most {hi} characters.")
            continue
        try:
            v = cast(value)
        except (TypeError, ValueError):
            raise ValueError(f"{key} must be a number.") from None
        if not lo <= v <= hi:
            raise ValueError(f"{key} must be between {lo:g} and {hi:g}.")
    for key, value in values.items():
        cast = PREFS[key][3]
        set_state(key, value.strip() if cast is str else cast(value))
    return all_prefs()


def ai_budget() -> float:
    return get("ai_monthly_budget_usd")

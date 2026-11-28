"""Watch-hours runway + film launch tracker.

Runway: a monthly simulation of trailing-12-month long-form watch hours.
  measured: past 12 months of long-form hours (silver_daily), each film's daily hours (film_daily)
  assumed (all adjustable, shown in the UI): films per year, how a film's hours decay after month 1,
  and multipliers for views and average view duration
A film's hours = views x average view duration, so better retention scales hours linearly.
"""
from datetime import date, timedelta

from .db import get_state

DEFAULT_TARGET_HOURS = 4000
HORIZON_MONTHS = 36
DEFAULT_DECAY = 0.85     # each month after the first earns this share of the previous month (assumption)
MONTH_DAYS = 30.4


def _rows(c, sql, args=()):
    return [dict(r) for r in c.execute(sql, args).fetchall()]


def film_stats(c) -> list[dict]:
    """Per long film: age, first-30-day hours, recent daily tail, lifetime hours (all measured)."""
    out = []
    for f in _rows(c, """SELECT post_id, COALESCE(title, '') title, date(published_at) published, duration_s
                         FROM posts WHERE platform='youtube' AND post_type='long' ORDER BY published_at"""):
        days = _rows(c, "SELECT date, views, watch_minutes FROM film_daily WHERE post_id=? ORDER BY date", (f["post_id"],))
        if not days:
            continue
        pub = date.fromisoformat(f["published"])
        last = date.fromisoformat(days[-1]["date"])
        age = (last - pub).days + 1
        h = [(date.fromisoformat(d["date"]) - pub).days for d in days]
        first30 = sum(d["watch_minutes"] or 0 for d, n in zip(days, h) if n < 30) / 60
        recent = [d["watch_minutes"] or 0 for d in days[-14:]]
        out.append({**f, "age_days": age, "hours_first30": round(first30, 2),
                    "tail_hours_per_day": round(sum(recent) / len(recent) / 60, 3) if age >= 21 else None,
                    "hours_total": round(sum(d["watch_minutes"] or 0 for d in days) / 60, 2),
                    "views_total": sum(d["views"] or 0 for d in days)})
    return out


def defaults(c) -> dict:
    """Parameter defaults derived from the films (n is tiny; the UI says so)."""
    films = film_stats(c)
    mature = [f for f in films if f["age_days"] >= 25] or films
    h30 = sum(f["hours_first30"] for f in mature) / len(mature) if mature else 25.0
    tails = [f["tail_hours_per_day"] for f in films if f["tail_hours_per_day"] is not None]
    tail = sum(tails) / len(tails) if tails else h30 / 30 * 0.1
    year_ago = (date.today() - timedelta(days=365)).isoformat()
    per_year = sum(f["published"] >= year_ago for f in films)
    return {"films_per_year": max(per_year, 1), "hours_first30": round(h30, 1), "tail_hours_per_day": round(tail, 3),
            "decay": DEFAULT_DECAY, "views_x": 1.0, "retention_x": 1.0, "n_films": len(films), "n_mature": len(mature)}


def film_curve(h30: float, tail_per_day: float, decay: float, months: int = 12) -> list[float]:
    """Hours earned in month 1..months after publish: month 1 = h30, then the tail decays monthly."""
    return [h30] + [tail_per_day * MONTH_DAYS * decay ** k for k in range(months - 1)]


def past_months(c) -> list[float]:
    """Long-form hours for each of the last 12 months, oldest first (month 12 = the most recent 30 days)."""
    today = date.today()
    out = []
    for m in range(12, 0, -1):
        end = today - timedelta(days=round((m - 1) * MONTH_DAYS))
        start = today - timedelta(days=round(m * MONTH_DAYS))
        v = c.execute("""SELECT COALESCE(SUM(yt_long_watch_minutes), 0) / 60.0 FROM silver_daily
                         WHERE date > ? AND date <= ?""", (start.isoformat(), end.isoformat())).fetchone()[0]
        out.append(v)
    return out


def simulate(past: list[float], existing: list[dict], p: dict, horizon: int = HORIZON_MONTHS,
             target_hours: int = DEFAULT_TARGET_HOURS) -> dict:
    """Trailing-12-month hours for each future month.
    existing: films already out, each {age_months, curve, first_month_left}. A film younger than a month
    only adds the rest of its first month (tail rate x days left), then continues on its curve.
    New films are spread evenly from next month on, with hours scaled by views_x * retention_x."""
    mult = p["views_x"] * p["retention_x"]
    new_curve = [h * mult for h in film_curve(p["hours_first30"], p["tail_hours_per_day"], p["decay"], 24)]
    future = [0.0] * horizon
    for f in existing:  # remaining tail of films already published (not scaled: they're already made)
        if f.get("first_month_left") is not None:
            future[0] += f["first_month_left"]
            offset = 0  # future month m -> curve month m+1
        else:
            offset = f["age_months"] - 1
        for m in range(horizon):
            if f.get("first_month_left") is not None and m == 0:
                continue
            k = offset + m + (0 if f.get("first_month_left") is not None else 1)
            if k < len(f["curve"]):
                future[m] += f["curve"][k]
    per_year = p["films_per_year"]
    if per_year > 0:
        gap = 12 / per_year
        t = 0.0
        while t < horizon:
            start = int(t)
            for m in range(start, horizon):
                k = m - start
                if k < len(new_curve):
                    future[m] += new_curve[k]
            t += gap
    series = past + future
    trailing = [sum(series[i - 11: i + 1]) for i in range(12, len(series))]
    hit = next((i + 1 for i, v in enumerate(trailing) if v >= target_hours), None)
    return {"trailing": [round(v, 1) for v in trailing], "month_hit": hit,
            "per_film_12mo": round(sum(new_curve[:12]), 1)}


def films_needed(past, existing, p, months: int = HORIZON_MONTHS,
                 target_hours: int = DEFAULT_TARGET_HOURS) -> int | None:
    """Smallest films/year that reaches the target within `months` (None if > 104/year)."""
    for n in range(1, 105):
        r = simulate(past, existing, {**p, "films_per_year": n}, months, target_hours)
        if r["month_hit"] is not None:
            return n
    return None


def runway(c, **overrides) -> dict:
    goal = c.execute("SELECT target FROM goals WHERE key = 'yt_watch_hours'").fetchone()
    target_hours = int(goal[0]) if goal else int(get_state("youtube_watch_hours_target", str(DEFAULT_TARGET_HOURS)))
    d = defaults(c)
    p = {**d, **{k: v for k, v in overrides.items() if v is not None}}
    past = past_months(c)
    existing = []
    for f in film_stats(c):
        tail = f["tail_hours_per_day"] or p["tail_hours_per_day"]
        young = f["age_days"] < MONTH_DAYS
        existing.append({"age_months": int(f["age_days"] // MONTH_DAYS),
                         "first_month_left": tail * (MONTH_DAYS - f["age_days"]) if young else None,
                         "curve": film_curve(f["hours_first30"], tail, p["decay"], 24)})
    sim = simulate(past, existing, p, target_hours=target_hours)
    today = date.today()
    months = [(today.replace(day=1) + timedelta(days=32 * (i + 1))).replace(day=1).isoformat()[:7] for i in range(HORIZON_MONTHS)]
    scen = []
    for per_year in (2, 6, 12, 24):
        row = {"films_per_year": per_year}
        for label, rx in (("now", 1.0), ("plus25", 1.25), ("plus50", 1.5)):
            r = simulate(past, existing, {**p, "films_per_year": per_year, "retention_x": rx},
                         target_hours=target_hours)
            row[label] = {"steady_hours": round(r["per_film_12mo"] * per_year), "month_hit": r["month_hit"]}
        scen.append(row)
    return {
        "target": target_hours, "horizon_months": HORIZON_MONTHS, "params": p, "defaults": d,
        "trailing_now": round(sum(past), 1), "past_months": [round(v, 1) for v in past],
        "months": months, "projection": sim["trailing"], "month_hit": sim["month_hit"],
        "hit_month_label": months[sim["month_hit"] - 1] if sim["month_hit"] else None,
        "per_film_12mo": sim["per_film_12mo"],
        "films_needed_3y": films_needed(past, existing, p, target_hours=target_hours),
        # Views multiplier per film needed to reach the target at a steady pace of N films/year.
        "views_x_needed": {n: round(target_hours / (n * sim["per_film_12mo"] / p["views_x"]), 1) if sim["per_film_12mo"] else None
                           for n in (6, 12, 24)},
        "scenarios": scen, "films": film_stats(c),
    }


# ---------------------------------------------------------------- launch tracker
CHECKPOINTS = (1, 3, 7, 14, 30, 90)


def launches(c) -> list[dict]:
    from .simple import _interp
    out = []
    for f in _rows(c, """SELECT p.post_id, p.title, date(p.published_at) published, p.duration_s, p.url
                         FROM posts p WHERE p.platform='youtube' AND p.post_type='long' ORDER BY p.published_at DESC"""):
        pub = date.fromisoformat(f["published"])
        days = _rows(c, "SELECT * FROM film_daily WHERE post_id=? ORDER BY date", (f["post_id"],))
        cv = ch = cs = 0
        series = []
        for d in days:
            n = (date.fromisoformat(d["date"]) - pub).days + 1
            cv += d["views"] or 0
            ch += (d["watch_minutes"] or 0) / 60
            cs += (d["subs_gained"] or 0) - (d["subs_lost"] or 0)
            series.append({"day": n, "date": d["date"], "views": d["views"], "hours": round((d["watch_minutes"] or 0) / 60, 2),
                           "cum_views": cv, "cum_hours": round(ch, 2), "cum_subs": cs})
        age = series[-1]["day"] if series else 0
        cps = []
        for n in CHECKPOINTS:
            row = next((s for s in reversed(series) if s["day"] <= n), None)
            cps.append({"day": n, "reached": age >= n,
                        "views": row["cum_views"] if row and age >= n else None,
                        "hours": row["cum_hours"] if row and age >= n else None,
                        "subs": row["cum_subs"] if row and age >= n else None})
        curve = _rows(c, """SELECT elapsed_ratio, audience_watch_ratio FROM retention_curves
                            WHERE platform='youtube' AND post_id=? ORDER BY elapsed_ratio""", (f["post_id"],))
        dur = f["duration_s"] or 0
        ret = {s: round(100 * min(_interp(curve, s / dur), 1.0), 1) for s in (30, 60, 120, 300) if curve and dur > s}
        src = _rows(c, "SELECT * FROM gold_video_sources WHERE post_id=?", (f["post_id"],))
        links = _rows(c, """SELECT p.post_id, COALESCE(p.title, substr(p.caption,1,90)) title, p.url, date(p.published_at) published
                            FROM content_links l JOIN posts p ON p.platform='instagram' AND p.post_id=l.ig_post_id
                            WHERE l.yt_post_id=? AND l.source != 'rejected'""", (f["post_id"],))
        out.append({**f, "age_days": age, "series": series, "checkpoints": cps,
                    "retention": ret, "curve": [{"t": round(p["elapsed_ratio"] * dur), "pct": round(100 * min(p["audience_watch_ratio"], 1.0), 1)} for p in curve],
                    "sources": src[0] if src else None, "linked_reels": links})
    return out

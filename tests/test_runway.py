"""Watch-hours runway model."""
from conftest import add_post, add_yt_day, days_ago

from backend.app import runway as rw

P = {"films_per_year": 0, "hours_first30": 30.0, "tail_hours_per_day": 0.5, "decay": 0.85, "views_x": 1.0, "retention_x": 1.0}


def test_film_curve_starts_with_first_month_then_decays():
    c = rw.film_curve(30, 0.5, 0.8, 4)
    assert c[0] == 30
    assert c[1] > c[2] > c[3]
    assert abs(c[2] / c[1] - 0.8) < 1e-9


def test_no_new_films_means_past_hours_drop_out():
    past = [100.0] * 12
    sim = rw.simulate(past, [], P, horizon=24)
    assert sim["trailing"][0] == 1100.0      # month 1: oldest past month dropped, nothing new added
    assert sim["trailing"][11] == 0.0        # after 12 months everything has dropped out
    assert sim["month_hit"] is None


def test_more_films_more_hours_and_multipliers_scale_linearly():
    past = [0.0] * 12
    a = rw.simulate(past, [], {**P, "films_per_year": 6})
    b = rw.simulate(past, [], {**P, "films_per_year": 12})
    assert b["trailing"][-1] > a["trailing"][-1]
    c = rw.simulate(past, [], {**P, "films_per_year": 6, "views_x": 2.0})
    assert abs(c["per_film_12mo"] - 2 * a["per_film_12mo"]) < 1e-6


def test_target_reached_and_films_needed():
    past = [0.0] * 12
    p = {**P, "hours_first30": 400.0, "tail_hours_per_day": 10.0}
    n = rw.films_needed(past, [], p)
    assert n is not None and n > 1
    assert rw.simulate(past, [], {**p, "films_per_year": n})["month_hit"] is not None
    assert rw.simulate(past, [], {**p, "films_per_year": n - 1})["month_hit"] is None


def test_young_film_only_adds_rest_of_first_month():
    past = [0.0] * 12
    young = {"age_months": 0, "first_month_left": 5.0, "curve": rw.film_curve(30, 0.5, 0.85, 24)}
    sim = rw.simulate(past, [young], P, horizon=3)
    assert abs(sim["trailing"][0] - 5.0) < 1e-9                       # not the full 30 h again
    assert abs(sim["trailing"][1] - (5.0 + young["curve"][1])) < 1e-9  # then its month-2 tail


def test_runway_and_launches_from_db(db):
    add_post(db, "youtube", "f1", "long", days_ago(40) + "T00:00:00Z", 1000, title="Film one", duration_s=1200)
    for n in range(40, 0, -1):
        db.execute("INSERT INTO film_daily (post_id, date, views, watch_minutes, subs_gained, subs_lost) VALUES (?,?,?,?,?,?)",
                   ("f1", days_ago(n), 20, 60.0 if n > 10 else 30.0, 1, 0))
        add_yt_day(db, days_ago(n), views=20, long_minutes=60.0)
    db.commit()
    r = rw.runway(db)
    assert r["defaults"]["n_films"] == 1
    assert r["films"][0]["hours_first30"] > 0
    assert len(r["projection"]) == rw.HORIZON_MONTHS
    lf = rw.launches(db)[0]
    assert lf["checkpoints"][0]["day"] == 1 and lf["checkpoints"][0]["views"] == 20
    assert lf["series"][-1]["cum_views"] == 800


def test_runway_uses_saved_watch_hour_target(db):
    from backend.app.db import set_state

    set_state("youtube_watch_hours_target", 12500)
    assert rw.runway(db)["target"] == 12500

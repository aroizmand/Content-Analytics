"""Quick sanity report from the local DB: python -m backend.scripts.summary"""
import sys

from backend.app.db import connect

# Windows defaults to cp1252 when output is redirected; titles with Japanese/emoji would crash.
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

PLATFORM = "youtube"


def main() -> None:
    with connect() as c:
        a = c.execute(
            "SELECT * FROM account_daily WHERE platform=? AND followers IS NOT NULL ORDER BY date DESC LIMIT 1",
            (PLATFORM,),
        ).fetchone()
        print(f"Latest snapshot {a['date']}: {a['followers']} subs, {a['total_views']} total views, "
              f"{a['total_posts']} videos")

        r = c.execute(
            """SELECT SUM(views) v, SUM(watch_minutes)/60.0 h, SUM(subs_gained) g, SUM(subs_lost) l
               FROM account_daily WHERE platform=? AND date >= date('now','-28 day')""", (PLATFORM,)
        ).fetchone()
        print(f"Last 28 days: {r['v']} views, {r['h'] or 0:.1f} watch hours, +{r['g']} / -{r['l']} subs")

        lt = c.execute(
            """SELECT p.post_type t, COUNT(*) n, SUM(m.watch_minutes)/60.0 h
               FROM posts p JOIN post_metrics_daily m USING (platform, post_id)
               WHERE p.platform=? AND m.date=(SELECT MAX(date) FROM post_metrics_daily)
               GROUP BY p.post_type""", (PLATFORM,)
        ).fetchall()
        for row in lt:
            print(f"  {row['t']:5s}: {row['n']} videos, {row['h'] or 0:.1f} lifetime watch hours")

        print("\nTop videos (lifetime views):")
        for row in c.execute(
            """SELECT p.title, p.post_type, m.views, m.avg_view_duration_s, p.duration_s
               FROM posts p JOIN post_metrics_daily m USING (platform, post_id)
               WHERE p.platform=? AND m.date=(SELECT MAX(date) FROM post_metrics_daily)
               ORDER BY m.views DESC LIMIT 8""", (PLATFORM,)
        ):
            pct = f"{100 * row['avg_view_duration_s'] / row['duration_s']:.0f}%" \
                if row["avg_view_duration_s"] and row["duration_s"] else "n/a"
            print(f"  {row['views']:>7}  {row['post_type']:5s} avg-viewed {pct:>4}  {row['title'][:60]}")

        for dim, title in [("traffic_source_90d", "Traffic sources, last 90 days (views)"),
                           ("ext_url_90d", "External referrers, last 90 days (views)")]:
            print(f"\n{title}:")
            rows = c.execute(
                """SELECT value, amount FROM audience_breakdown
                   WHERE platform=? AND dimension=? AND metric='views'
                     AND date=(SELECT MAX(date) FROM audience_breakdown WHERE dimension=?)
                   ORDER BY amount DESC LIMIT 8""", (PLATFORM, dim, dim)
            ).fetchall()
            print("\n".join(f"  {int(x['amount']):>7}  {x['value']}" for x in rows) or "  (none)")

        n = c.execute("SELECT COUNT(DISTINCT post_id) FROM retention_curves WHERE platform=?", (PLATFORM,)).fetchone()[0]
        print(f"\nRetention curves stored for {n} videos")

    instagram_summary()
    goals_summary()
    sources_summary()
    from backend.app.tagging import review_note
    print(f"\nTags: {review_note()}")


def goals_summary() -> None:
    print("\n=== Goals (gold_goals) ===")
    with connect() as c:
        for g in c.execute("SELECT * FROM gold_goals"):
            cur = f"{g['current']:,.1f}" if g["current"] is not None else "n/a"
            tgt = f" / {g['target']:,.0f}" if g["target"] else ""
            pace = f", pace {g['pace_per_day']:.2f}/day" if g["pace_per_day"] is not None else ""
            eta = f", at this pace: {g['projected_date']}" if g["projected_date"] else ""
            print(f"  {g['key']:22s} {cur}{tgt} (baseline {g['baseline']:,.0f}){pace}{eta}")


def instagram_summary() -> None:
    IG = "instagram"
    with connect() as c:
        a = c.execute(
            "SELECT date, followers FROM account_daily WHERE platform=? AND followers IS NOT NULL "
            "ORDER BY date DESC LIMIT 1", (IG,)).fetchone()
        print("\n=== Instagram ===")
        if not a:
            print("  No data yet (token not set up or first run failed; see ingest_runs).")
            return
        print(f"Latest snapshot {a['date']}: {a['followers']} followers")

        r = {x["metric"]: x["v"] for x in c.execute(
            """SELECT metric, SUM(value) v FROM account_metrics_daily
               WHERE platform=? AND date >= date('now','-28 day') GROUP BY metric""", (IG,))}
        print(f"Last 28 days: {r.get('views') or 0:.0f} views, {r.get('reach') or 0:.0f} reach (summed daily), "
              f"+{r.get('follows_and_unfollows:FOLLOWER') or 0:.0f} follows / "
              f"-{r.get('follows_and_unfollows:NON_FOLLOWER') or 0:.0f} unfollows")

        reels = [x["views"] for x in c.execute(
            """SELECT m.views FROM posts p JOIN post_metrics_daily m USING (platform, post_id)
               WHERE p.platform=? AND p.post_type='reel' AND m.views IS NOT NULL
                 AND m.date=(SELECT MAX(date) FROM post_metrics_daily WHERE platform=?)
               ORDER BY m.views""", (IG, IG))]
        if reels:
            k = len(reels)
            med = reels[k // 2] if k % 2 else (reels[k // 2 - 1] + reels[k // 2]) / 2
            print(f"Reels: {k}, median {med:,.0f} views, "
                  f"{sum(v > 10000 for v in reels)} over 10K, best {max(reels):,}")

        print("\nTop reels (views):")
        for x in c.execute(
            """SELECT p.title, m.views, m.saves, m.shares, m.avg_view_duration_s
               FROM posts p JOIN post_metrics_daily m USING (platform, post_id)
               WHERE p.platform=? AND p.post_type='reel'
                 AND m.date=(SELECT MAX(date) FROM post_metrics_daily WHERE platform=?)
               ORDER BY m.views DESC LIMIT 8""", (IG, IG)):
            avg = f"{x['avg_view_duration_s']:.1f}s" if x["avg_view_duration_s"] else "n/a"
            print(f"  {x['views'] or 0:>7}  avg-watch {avg:>6}  saves {x['saves'] or 0:>4}  "
                  f"shares {x['shares'] or 0:>4}  {(x['title'] or '')[:50]}")

        bio = c.execute(
            """SELECT SUM(value) FROM post_metrics_extra
               WHERE platform=? AND metric='profile_activity:BIO_LINK_CLICKED'
                 AND date=(SELECT MAX(date) FROM post_metrics_extra WHERE platform=?)""", (IG, IG)).fetchone()[0]
        story = c.execute(
            """SELECT COUNT(DISTINCT post_id), SUM(value) FROM post_metrics_extra e
               WHERE platform=? AND metric='link_clicks'
                 AND date=(SELECT MAX(date) FROM post_metrics_extra x
                           WHERE x.platform=e.platform AND x.post_id=e.post_id)""", (IG,)).fetchone()
        print(f"\nBio-link taps attributed to posts (lifetime): {bio or 0:.0f}")
        print(f"Story link-sticker taps: {story[1] or 0:.0f} across {story[0]} captured stories")



def sources_summary() -> None:
    print("\n=== YouTube: subscribers and Instagram traffic per format (gold_video_sources) ===")
    with connect() as c:
        for r in c.execute(
            """SELECT post_type, COUNT(*) n, SUM(views) v, SUM(subs_gained - subs_lost) net,
                      ROUND(1000.0 * SUM(subs_gained - subs_lost) / NULLIF(SUM(views), 0), 1) per1k,
                      COALESCE(SUM(instagram_views), 0) ig
               FROM gold_video_sources GROUP BY post_type"""):
            print(f"  {r['post_type']:5s} {r['n']:>3} videos, {r['v'] or 0:>6,} views, net +{r['net'] or 0:.0f} subs "
                  f"({r['per1k'] or 0} per 1K views), {r['ig']:.0f} views from Instagram")


if __name__ == "__main__":
    main()

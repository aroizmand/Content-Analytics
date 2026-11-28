-- Silver and gold views over the ingested tables. Recreated on every init_db().
-- Bronze = raw_responses; silver = base tables + silver_* views; gold = gold_* views.

-- ---------------------------------------------------------------- silver
-- Per-post daily gains from cumulative snapshots. gap_days > 1 means the job missed
-- days and the gain covers the whole gap.
DROP VIEW IF EXISTS silver_post_daily;
CREATE VIEW silver_post_daily AS
SELECT platform, post_id, date, views, likes, comments, shares, saves, reach,
       views - LAG(views) OVER w AS views_gain,
       CAST(julianday(date) - julianday(LAG(date) OVER w) AS INTEGER) AS gap_days
FROM post_metrics_daily
WINDOW w AS (PARTITION BY platform, post_id ORDER BY date);

-- Views at a fixed age so old and new posts compare fairly. Takes the first snapshot
-- on or up to 2 days after the target age; NULL if we were not tracking then.
DROP VIEW IF EXISTS silver_post_age;
CREATE VIEW silver_post_age AS
SELECT p.platform, p.post_id, p.post_type, p.title, date(p.published_at) AS published,
       CAST(julianday('now') - julianday(p.published_at) AS INTEGER) AS age_days,
       (SELECT m.views FROM post_metrics_daily m WHERE m.platform = p.platform AND m.post_id = p.post_id
          AND m.date BETWEEN date(p.published_at, '+1 day') AND date(p.published_at, '+3 day')
          ORDER BY m.date LIMIT 1) AS views_d1,
       (SELECT m.views FROM post_metrics_daily m WHERE m.platform = p.platform AND m.post_id = p.post_id
          AND m.date BETWEEN date(p.published_at, '+7 day') AND date(p.published_at, '+9 day')
          ORDER BY m.date LIMIT 1) AS views_d7,
       (SELECT m.views FROM post_metrics_daily m WHERE m.platform = p.platform AND m.post_id = p.post_id
          AND m.date BETWEEN date(p.published_at, '+30 day') AND date(p.published_at, '+32 day')
          ORDER BY m.date LIMIT 1) AS views_d30,
       (SELECT m.views FROM post_metrics_daily m WHERE m.platform = p.platform AND m.post_id = p.post_id
          ORDER BY m.date DESC LIMIT 1) AS views_latest
FROM posts p;

-- One row per day: both platforms side by side.
DROP VIEW IF EXISTS silver_daily;
CREATE VIEW silver_daily AS
WITH days AS (SELECT DISTINCT date FROM account_daily),
     m AS (SELECT platform, date, metric, value FROM account_metrics_daily)
SELECT d.date,
       yt.followers AS yt_subscribers, yt.views AS yt_views, yt.watch_minutes AS yt_watch_minutes,
       yt.subs_gained AS yt_subs_gained, yt.subs_lost AS yt_subs_lost,
       CASE WHEN yt.views IS NOT NULL THEN COALESCE((SELECT value FROM m WHERE platform = 'youtube' AND date = d.date AND metric = 'views:ct:shorts'), 0) END AS yt_shorts_views,
       CASE WHEN yt.views IS NOT NULL THEN COALESCE((SELECT value FROM m WHERE platform = 'youtube' AND date = d.date AND metric = 'views:ct:videoOnDemand'), 0) END AS yt_long_views,
       CASE WHEN yt.views IS NOT NULL THEN COALESCE((SELECT value FROM m WHERE platform = 'youtube' AND date = d.date AND metric = 'watch_minutes:ct:videoOnDemand'), 0) END AS yt_long_watch_minutes,
       CASE WHEN yt.views IS NOT NULL THEN COALESCE((SELECT value FROM m WHERE platform = 'youtube' AND date = d.date AND metric = 'views:src:EXT_URL'), 0) END AS yt_external_views,
       ig.followers AS ig_followers,
       (SELECT value FROM m WHERE platform = 'instagram' AND date = d.date AND metric = 'views') AS ig_views,
       (SELECT value FROM m WHERE platform = 'instagram' AND date = d.date AND metric = 'views:REEL') AS ig_reel_views,
       (SELECT value FROM m WHERE platform = 'instagram' AND date = d.date AND metric = 'views:STORY') AS ig_story_views,
       (SELECT value FROM m WHERE platform = 'instagram' AND date = d.date AND metric = 'reach') AS ig_reach,
       (SELECT value FROM m WHERE platform = 'instagram' AND date = d.date AND metric = 'follows_and_unfollows:FOLLOWER') AS ig_follows,
       (SELECT value FROM m WHERE platform = 'instagram' AND date = d.date AND metric = 'follows_and_unfollows:NON_FOLLOWER') AS ig_unfollows
FROM days d
LEFT JOIN account_daily yt ON yt.platform = 'youtube' AND yt.date = d.date
LEFT JOIN account_daily ig ON ig.platform = 'instagram' AND ig.date = d.date;

-- ---------------------------------------------------------------- gold
-- Reel -> YouTube funnel, per day. Story link-sticker taps are attributed to the day the
-- story was posted (latest snapshot). Correlation only: shows co-movement, not cause.
DROP VIEW IF EXISTS gold_reel_to_youtube_daily;
CREATE VIEW gold_reel_to_youtube_daily AS
SELECT s.date, s.ig_reel_views, s.ig_story_views,
       (SELECT SUM(e.value) FROM post_metrics_extra e JOIN posts p USING (platform, post_id)
         WHERE e.platform = 'instagram' AND e.metric = 'link_clicks' AND date(p.published_at) = s.date
           AND e.date = (SELECT MAX(x.date) FROM post_metrics_extra x
                         WHERE x.platform = e.platform AND x.post_id = e.post_id AND x.metric = 'link_clicks')
       ) AS ig_story_link_taps,
       s.yt_external_views, s.yt_long_views, s.yt_subs_gained
FROM silver_daily s;

-- Every metric a goal can be set on: current value, daily pace (NULL when a pace makes
-- no sense, e.g. rolling 28-day totals) and how it is measured. Keys match goals.CATALOG.
DROP VIEW IF EXISTS silver_goal_metrics;
CREATE VIEW silver_goal_metrics AS
WITH
yt_subs AS (
  SELECT (SELECT followers FROM account_daily WHERE platform = 'youtube' AND followers IS NOT NULL
          ORDER BY date DESC LIMIT 1) AS cur,
         (SELECT SUM(subs_gained - subs_lost) / 90.0 FROM account_daily
          WHERE platform = 'youtube' AND date >= date('now', '-90 day')) AS pace),
yt_hours AS (
  SELECT (SELECT SUM(value) / 60.0 FROM account_metrics_daily WHERE platform = 'youtube'
          AND metric = 'watch_minutes:ct:videoOnDemand' AND date > date('now', '-365 day')) AS cur,
         (SELECT SUM(value) / 60.0 / 90.0 FROM account_metrics_daily WHERE platform = 'youtube'
          AND metric = 'watch_minutes:ct:videoOnDemand' AND date > date('now', '-90 day')) AS pace),
ig_f AS (
  SELECT (SELECT followers FROM account_daily WHERE platform = 'instagram' AND followers IS NOT NULL
          ORDER BY date DESC LIMIT 1) AS cur,
         (SELECT CASE WHEN COUNT(*) >= 7 THEN (MAX(followers) - MIN(followers)) * 1.0
                      / (julianday(MAX(date)) - julianday(MIN(date))) END
          FROM account_daily WHERE platform = 'instagram' AND followers IS NOT NULL
            AND date >= date('now', '-90 day')) AS pace),
reels AS (
  SELECT views_latest AS v, ROW_NUMBER() OVER (ORDER BY views_latest) AS rn, COUNT(*) OVER () AS n
  FROM silver_post_age WHERE platform = 'instagram' AND post_type = 'reel' AND views_latest IS NOT NULL),
ig_med AS (SELECT AVG(v) AS cur FROM reels WHERE rn IN ((n + 1) / 2, (n + 2) / 2))
SELECT 'yt_subscribers' AS key, cur, pace, 'net subs/day, last 90 days' AS note FROM yt_subs
UNION ALL SELECT 'yt_watch_hours', cur, pace,
  'trailing 365 days, long-form (incl. unlisted/private, so slightly above the official number); pace = last 90 days, ignores hours dropping out of the window' FROM yt_hours
UNION ALL SELECT 'yt_views_28d',
  (SELECT SUM(views) FROM account_daily WHERE platform = 'youtube' AND date > date('now', '-28 day')), NULL,
  'all YouTube views, last 28 days (the last 2-3 days are usually still missing)'
UNION ALL SELECT 'yt_uploads_30d',
  (SELECT COUNT(*) FROM posts WHERE platform = 'youtube' AND date(published_at) > date('now', '-30 day')), NULL,
  'Shorts + long-form published in the last 30 days'
UNION ALL SELECT 'ig_followers', cur, pace, 'pace from daily snapshots, last 90 days (needs 7+ days)' FROM ig_f
UNION ALL SELECT 'ig_views_28d',
  (SELECT SUM(value) FROM account_metrics_daily WHERE platform = 'instagram' AND metric = 'views'
     AND date > date('now', '-28 day')), NULL,
  'all Instagram views, last 28 days (can lag up to 48h)'
UNION ALL SELECT 'ig_median_reel_views', cur, NULL, 'lifetime views, all reels' FROM ig_med
UNION ALL SELECT 'ig_posts_30d',
  (SELECT COUNT(*) FROM posts WHERE platform = 'instagram' AND post_type != 'story'
     AND date(published_at) > date('now', '-30 day')), NULL,
  'reels, posts and carousels published in the last 30 days (stories excluded)';

-- Goals: baseline, current, target and projected date at the last-90-day pace.
DROP VIEW IF EXISTS gold_goals;
CREATE VIEW gold_goals AS
SELECT g.key, g.platform, g.metric, g.baseline, g.baseline_date, g.target, g.target_date,
       m.cur AS current, m.pace AS pace_per_day,
       CASE WHEN g.target IS NOT NULL AND m.pace > 0 AND m.cur < g.target
            THEN date('now', '+' || CAST((g.target - m.cur) / m.pace AS INTEGER) || ' day') END AS projected_date,
       m.note, g.achieved_at, g.achieved_value
FROM goals g
JOIN silver_goal_metrics m USING (key);

-- Content patterns: per tag value, how posts perform. Lifetime views are age-biased
-- (older posts had longer), so medians of views_d7 are shown once enough posts have them.
-- n < 8 is flagged: too few to judge.
DROP VIEW IF EXISTS gold_content_patterns;
CREATE VIEW gold_content_patterns AS
WITH base AS (
  SELECT p.platform, p.post_type, a.views_latest AS views, a.views_d7,
         m.saves, m.shares, m.reach, m.avg_view_duration_s,
         t.hook_type, t.pillar, COALESCE(t.series, '(none)') AS series,
         COALESCE(substr(t.location, 1, instr(t.location || ' /', ' /') - 1), '(unknown)') AS country,
         CASE t.has_youtube_cta WHEN 1 THEN 'yes' ELSE 'no' END AS youtube_cta, t.reviewed
  FROM content_tags t
  JOIN posts p USING (platform, post_id)
  JOIN silver_post_age a USING (platform, post_id)
  LEFT JOIN post_metrics_daily m ON m.platform = p.platform AND m.post_id = p.post_id
       AND m.date = (SELECT MAX(date) FROM post_metrics_daily x WHERE x.platform = p.platform AND x.post_id = p.post_id)
  WHERE p.post_type IN ('reel', 'short', 'long')
),
long_form AS (
  SELECT platform, post_type, 'hook_type' AS dimension, hook_type AS value, views, views_d7, saves, shares, reach, avg_view_duration_s, reviewed FROM base
  UNION ALL SELECT platform, post_type, 'pillar', pillar, views, views_d7, saves, shares, reach, avg_view_duration_s, reviewed FROM base
  UNION ALL SELECT platform, post_type, 'series', series, views, views_d7, saves, shares, reach, avg_view_duration_s, reviewed FROM base
  UNION ALL SELECT platform, post_type, 'country', country, views, views_d7, saves, shares, reach, avg_view_duration_s, reviewed FROM base
  UNION ALL SELECT platform, post_type, 'youtube_cta', youtube_cta, views, views_d7, saves, shares, reach, avg_view_duration_s, reviewed FROM base
),
ranked AS (
  SELECT *, ROW_NUMBER() OVER (PARTITION BY platform, post_type, dimension, value ORDER BY views) AS rn,
            COUNT(*) OVER (PARTITION BY platform, post_type, dimension, value) AS n
  FROM long_form WHERE views IS NOT NULL
)
SELECT platform, post_type, dimension, value, n,
       AVG(CASE WHEN rn IN ((n + 1) / 2, (n + 2) / 2) THEN views END) AS median_views,
       MAX(views) AS best_views,
       SUM(views > 10000) AS over_10k,
       COUNT(views_d7) AS n_with_d7,
       ROUND(1000.0 * SUM(saves) / NULLIF(SUM(reach), 0), 1) AS saves_per_1k_reach,
       ROUND(1000.0 * SUM(shares) / NULLIF(SUM(reach), 0), 1) AS shares_per_1k_reach,
       ROUND(AVG(avg_view_duration_s), 1) AS avg_watch_s,
       SUM(reviewed) AS n_reviewed,
       CASE WHEN n < 8 THEN 'too few to judge' END AS caution
FROM ranked
GROUP BY platform, post_type, dimension, value;

-- Per YouTube video: where views came from and how many subscribers it brought (lifetime,
-- latest snapshot). instagram_views sums referrers containing "instagram" (instagram.com,
-- l.instagram.com, the "Instagram" app). linked_reel_views = the same video's IG reel, if linked.
DROP VIEW IF EXISTS gold_video_sources;
CREATE VIEW gold_video_sources AS
WITH latest AS (
  SELECT post_id, metric, value FROM post_metrics_extra e
  WHERE platform = 'youtube'
    AND date = (SELECT MAX(date) FROM post_metrics_extra x
                WHERE x.platform = 'youtube' AND x.post_id = e.post_id AND x.metric LIKE 'views:src:%')
),
agg AS (
  SELECT post_id,
         SUM(CASE WHEN metric LIKE 'views:src:%' THEN value END) AS src_views,
         SUM(CASE WHEN metric = 'views:src:SHORTS' THEN value END) AS shorts_feed,
         SUM(CASE WHEN metric = 'views:src:SUBSCRIBER' THEN value END) AS subscriber_feed,
         SUM(CASE WHEN metric IN ('views:src:YT_SEARCH') THEN value END) AS search,
         SUM(CASE WHEN metric IN ('views:src:RELATED_VIDEO', 'views:src:END_SCREEN') THEN value END) AS suggested,
         SUM(CASE WHEN metric IN ('views:src:YT_CHANNEL', 'views:src:YT_OTHER_PAGE', 'views:src:YT_PLAYLIST_PAGE', 'views:src:PLAYLIST') THEN value END) AS channel_browse,
         SUM(CASE WHEN metric = 'views:src:EXT_URL' THEN value END) AS external,
         SUM(CASE WHEN metric LIKE 'views:ext:%' AND lower(metric) LIKE '%instagram%' THEN value END) AS instagram_views
  FROM latest GROUP BY post_id
),
subs AS (
  SELECT post_id,
         MAX(CASE WHEN metric = 'subscribers_gained' THEN value END) AS subs_gained,
         MAX(CASE WHEN metric = 'subscribers_lost' THEN value END) AS subs_lost
  FROM post_metrics_extra e
  WHERE platform = 'youtube' AND metric IN ('subscribers_gained', 'subscribers_lost')
    AND date = (SELECT MAX(date) FROM post_metrics_extra x WHERE x.platform = 'youtube' AND x.post_id = e.post_id
                AND x.metric = 'subscribers_gained')
  GROUP BY post_id
)
SELECT p.post_id, p.post_type, p.title, date(p.published_at) AS published, a.views_latest AS views,
       s.subs_gained, s.subs_lost,
       ROUND(1000.0 * (s.subs_gained - s.subs_lost) / NULLIF(a.views_latest, 0), 2) AS net_subs_per_1k_views,
       g.shorts_feed, g.subscriber_feed, g.search, g.suggested, g.channel_browse, g.external, g.instagram_views,
       ROUND(100.0 * g.instagram_views / NULLIF(g.src_views, 0), 1) AS instagram_pct,
       (SELECT SUM(m.views) FROM content_links l JOIN post_metrics_daily m
          ON m.platform = 'instagram' AND m.post_id = l.ig_post_id
          AND m.date = (SELECT MAX(date) FROM post_metrics_daily x WHERE x.platform = 'instagram' AND x.post_id = l.ig_post_id)
        WHERE l.yt_post_id = p.post_id AND l.source != 'rejected') AS linked_reel_views
FROM posts p
JOIN silver_post_age a ON a.platform = p.platform AND a.post_id = p.post_id
LEFT JOIN agg g ON g.post_id = p.post_id
LEFT JOIN subs s ON s.post_id = p.post_id
WHERE p.platform = 'youtube';

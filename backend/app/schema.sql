-- One row per platform per day. Followers/total_* are point-in-time snapshots;
-- views/watch/subs_* come from the platform's daily analytics.
CREATE TABLE IF NOT EXISTS account_daily (
  platform TEXT NOT NULL,
  date TEXT NOT NULL,
  followers INTEGER,
  total_views INTEGER,
  total_posts INTEGER,
  views INTEGER,
  watch_minutes REAL,
  subs_gained INTEGER,
  subs_lost INTEGER,
  avg_view_duration_s REAL,
  PRIMARY KEY (platform, date)
);

CREATE TABLE IF NOT EXISTS posts (
  platform TEXT NOT NULL,
  post_id TEXT NOT NULL,
  title TEXT,
  caption TEXT,
  url TEXT,
  post_type TEXT,
  published_at TEXT,
  duration_s INTEGER,
  thumbnail_url TEXT,
  first_seen TEXT DEFAULT (datetime('now')),
  PRIMARY KEY (platform, post_id)
);

-- Daily snapshot of cumulative counters per post.
CREATE TABLE IF NOT EXISTS post_metrics_daily (
  platform TEXT NOT NULL,
  post_id TEXT NOT NULL,
  date TEXT NOT NULL,
  views INTEGER,
  likes INTEGER,
  comments INTEGER,
  shares INTEGER,
  saves INTEGER,
  reach INTEGER,
  watch_minutes REAL,
  avg_view_duration_s REAL,
  PRIMARY KEY (platform, post_id, date)
);

-- Extra daily account metrics in long form (e.g. Instagram reach, follows, unfollows).
CREATE TABLE IF NOT EXISTS account_metrics_daily (
  platform TEXT NOT NULL,
  date TEXT NOT NULL,
  metric TEXT NOT NULL,
  value REAL,
  PRIMARY KEY (platform, date, metric)
);

-- Extra per-post metrics in long form (e.g. skip rate, bio-link taps, story link clicks).
CREATE TABLE IF NOT EXISTS post_metrics_extra (
  platform TEXT NOT NULL,
  post_id TEXT NOT NULL,
  date TEXT NOT NULL,
  metric TEXT NOT NULL,
  value REAL,
  PRIMARY KEY (platform, post_id, date, metric)
);

-- Bronze: raw API responses (gzip JSON), append-only; tokens stripped.
CREATE TABLE IF NOT EXISTS raw_responses (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  platform TEXT NOT NULL,
  fetched_at TEXT NOT NULL,
  endpoint TEXT NOT NULL,
  params TEXT,
  status INTEGER,
  body_sha256 TEXT,
  body_gz BLOB
);
CREATE INDEX IF NOT EXISTS raw_responses_key ON raw_responses (platform, endpoint, params, id);

-- Latest retention curve per video (YouTube only; overwritten on refresh).
CREATE TABLE IF NOT EXISTS retention_curves (
  platform TEXT NOT NULL,
  post_id TEXT NOT NULL,
  elapsed_ratio REAL NOT NULL,
  audience_watch_ratio REAL,
  relative_retention REAL,
  captured_at TEXT,
  PRIMARY KEY (platform, post_id, elapsed_ratio)
);

CREATE TABLE IF NOT EXISTS audience_breakdown (
  platform TEXT NOT NULL,
  date TEXT NOT NULL,
  dimension TEXT NOT NULL,   -- e.g. country, ageGroup, trafficSource
  value TEXT NOT NULL,
  metric TEXT NOT NULL,
  amount REAL,
  PRIMARY KEY (platform, date, dimension, value, metric)
);

-- AI pre-tags; the creator reviews (reviewed = 1) and corrects.
CREATE TABLE IF NOT EXISTS content_tags (
  platform TEXT NOT NULL,
  post_id TEXT NOT NULL,
  hook_type TEXT,
  pillar TEXT,
  series TEXT,
  topic TEXT,
  tag_source TEXT DEFAULT 'claude',
  reviewed INTEGER DEFAULT 0,
  updated_at TEXT DEFAULT (datetime('now')),
  PRIMARY KEY (platform, post_id)
);

-- Same video posted on both platforms (IG reel <-> YT Short). AI proposes, the creator confirms.
CREATE TABLE IF NOT EXISTS content_links (
  ig_post_id TEXT NOT NULL,
  yt_post_id TEXT NOT NULL,
  confidence REAL,
  source TEXT DEFAULT 'claude',
  reviewed INTEGER DEFAULT 0,
  PRIMARY KEY (ig_post_id, yt_post_id)
);

-- Claude API spend, for the monthly budget guard.
CREATE TABLE IF NOT EXISTS ai_usage (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  at TEXT NOT NULL,
  purpose TEXT,
  model TEXT,
  input_tokens INTEGER,
  output_tokens INTEGER,
  cost_usd REAL
);

-- Claude's cached per-post "field notes" (written once a post is 7+ days old).
CREATE TABLE IF NOT EXISTS post_verdicts (
  platform TEXT NOT NULL,
  post_id TEXT NOT NULL,
  verdict TEXT,
  likely_why TEXT,
  next_time TEXT,
  metrics TEXT,
  model TEXT,
  created_at TEXT,
  PRIMARY KEY (platform, post_id)
);

-- Claude's monthly debrief (structured JSON) + the exact input it was given.
CREATE TABLE IF NOT EXISTS ai_reviews (
  month TEXT PRIMARY KEY,
  review TEXT,
  input TEXT,
  partial INTEGER DEFAULT 0,
  model TEXT,
  created_at TEXT
);

-- Experiment log: debrief actions (or own ideas) tracked from planned -> running -> done/dropped.
-- Results are computed live from the data (experiments.py); only status/dates/metric/notes are stored.
CREATE TABLE IF NOT EXISTS experiments (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title TEXT NOT NULL,
  hypothesis TEXT,
  metric TEXT,
  source TEXT DEFAULT 'manual',      -- 'debrief' | 'manual'
  source_month TEXT,
  status TEXT DEFAULT 'planned',     -- planned | running | done | dropped
  started_on TEXT,
  ended_on TEXT,
  hours_per_week REAL,
  notes TEXT,
  created_at TEXT DEFAULT (datetime('now','localtime')),
  UNIQUE (source_month, title)
);

-- Long films: per-day views / watch time / subs since publish (YouTube Analytics, dimension=day, filter=video).
CREATE TABLE IF NOT EXISTS film_daily (
  post_id TEXT NOT NULL,
  date TEXT NOT NULL,
  views INTEGER,
  watch_minutes REAL,
  subs_gained INTEGER,
  subs_lost INTEGER,
  PRIMARY KEY (post_id, date)
);

-- Comment text only (no commenter names). parent_id set for replies.
CREATE TABLE IF NOT EXISTS comments (
  platform TEXT NOT NULL,
  comment_id TEXT NOT NULL,
  post_id TEXT NOT NULL,
  parent_id TEXT,
  text TEXT,
  like_count INTEGER,
  published_at TEXT,
  fetched_at TEXT,
  PRIMARY KEY (platform, comment_id)
);
CREATE INDEX IF NOT EXISTS idx_comments_post ON comments (platform, post_id);

-- Claude's comment-theme summaries (structured JSON), newest last.
CREATE TABLE IF NOT EXISTS comment_themes (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  created_at TEXT,
  days INTEGER,
  n_comments INTEGER,
  platforms TEXT,
  output TEXT,
  model TEXT
);

-- Active goals: at most one per metric (key = a goals.CATALOG key). Set in Settings > Goals.
-- achieved_at is filled by the daily job the first time current >= target.
CREATE TABLE IF NOT EXISTS goals (
  key TEXT PRIMARY KEY,
  platform TEXT,
  metric TEXT,
  baseline REAL,
  baseline_date TEXT,
  target REAL,
  target_date TEXT,
  note TEXT,
  achieved_at TEXT,
  achieved_value REAL
);

-- Goals that were reached, replaced by a new target, or removed.
CREATE TABLE IF NOT EXISTS goal_history (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  key TEXT NOT NULL,
  platform TEXT,
  baseline REAL,
  baseline_date TEXT,
  target REAL,
  target_date TEXT,
  ended_on TEXT,
  outcome TEXT,          -- achieved | replaced | removed
  final_value REAL,
  achieved_at TEXT
);

-- Small key/value store for operational state (token deadlines, backup mirror result,
-- last notification per alert) used by alerts.
CREATE TABLE IF NOT EXISTS app_state (
  key TEXT PRIMARY KEY,
  value TEXT,
  updated_at TEXT
);

CREATE TABLE IF NOT EXISTS ingest_runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  platform TEXT,
  started_at TEXT,
  finished_at TEXT,
  status TEXT,
  detail TEXT
);


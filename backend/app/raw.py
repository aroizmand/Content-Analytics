"""Bronze layer: every raw API response, append-only, gzip-compressed.

Lets us re-derive silver tables when a metric's meaning changes, and keeps data that
cannot be re-fetched (follower snapshots, 24h story insights, demographics).
Identical bodies for the same request are stored once (dedupe on sha256 of the latest).
"""
import gzip
import hashlib
import json
import re
from datetime import datetime

from .db import connect

_TOKEN_RE = re.compile(r"(access_token|input_token|key)=[^&]+")


def _clean(url: str) -> str:
    return _TOKEN_RE.sub(r"\1=REDACTED", url)


def record(platform: str, endpoint: str, params: dict | None, status: int, body: bytes | str) -> None:
    if isinstance(body, str):
        body = body.encode("utf-8")
    params = {k: v for k, v in (params or {}).items() if k not in ("access_token", "input_token", "key")}
    endpoint = _clean(endpoint)
    params_json = json.dumps(params, sort_keys=True, default=str)
    digest = hashlib.sha256(body).hexdigest()
    try:
        with connect() as c:
            last = c.execute(
                """SELECT body_sha256 FROM raw_responses WHERE platform=? AND endpoint=? AND params=?
                   ORDER BY id DESC LIMIT 1""", (platform, endpoint, params_json)).fetchone()
            if last and last[0] == digest:
                return
            c.execute(
                """INSERT INTO raw_responses (platform, fetched_at, endpoint, params, status, body_sha256, body_gz)
                   VALUES (?,?,?,?,?,?,?)""",
                (platform, datetime.now().isoformat(timespec="seconds"), endpoint, params_json, status,
                 digest, gzip.compress(body)),
            )
    except Exception as e:  # never let bronze capture break ingestion
        print(f"[raw] could not record {endpoint}: {e}")


def yt_exec(request):
    """Execute a googleapiclient request and record the raw response."""
    from googleapiclient.errors import HttpError

    try:
        res = request.execute()
    except HttpError as e:
        record("youtube", request.uri, None, int(e.resp.status), e.content or b"")
        raise
    record("youtube", request.uri, None, 200, json.dumps(res))
    return res

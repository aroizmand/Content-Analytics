"""One-time YouTube OAuth. Opens a browser; saves a refresh token to DATA_DIR.

Run from the repo root:  python -m backend.scripts.auth_youtube
"""
import json

from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

from backend.app.config import YOUTUBE_SCOPES
from backend.app.credentials import get_secret, set_secret


def main() -> None:
    client_config = get_secret("youtube_oauth_client")
    if not client_config:
        raise SystemExit("Google OAuth client is not set up. Open Content Analytics > Setup first.")
    flow = InstalledAppFlow.from_client_config(json.loads(client_config), YOUTUBE_SCOPES)
    # access_type=offline + prompt=consent guarantees a refresh token is issued.
    creds = flow.run_local_server(port=0, access_type="offline", prompt="consent")
    set_secret("youtube_credentials", creds.to_json())
    yt = build("youtube", "v3", credentials=creds, cache_discovery=False)
    ch = yt.channels().list(part="snippet,statistics", mine=True).execute()["items"][0]
    st = ch["statistics"]
    print(f"Connected channel: {ch['snippet']['title']} ({ch['id']}) - "
          f"{st.get('subscriberCount', '?')} subs, {st.get('videoCount', '?')} videos")
    print("If this is not the intended channel, reconnect and choose the correct account.")


if __name__ == "__main__":
    main()

# Content Analytics: connection guide

The same guide is built into the app (**Help**), with a ready-made message for each step that you can paste into an AI assistant. This guide is for the person who owns the social accounts. You do not need to edit code to connect them. The steps in the provider consoles create credentials; the app's **Settings → Connections** screen saves those credentials securely on this computer.

## Before you start

- Install and open Content Analytics, then open **Settings → Connections** (the ⚙ button).
- Use the Google account that owns or manages the YouTube channel.
- For Instagram, the account must be a **Creator** or **Business** account connected to a Facebook Page that you manage.
- Never send access tokens, API keys, OAuth JSON files, or screenshots containing them to anyone. Do not put them in email, chat, or GitHub.
- If you do not want AI features, leave the Anthropic section blank. Basic analytics do not require an AI key.

## Connect YouTube

YouTube uses Google's sign-in page. You do not paste a YouTube password or API token into the app.

### 1. Create a Google Cloud project and enable the APIs

1. Open [Google Cloud Console](https://console.cloud.google.com/) and sign in with the channel owner's Google account.
2. Create a project (for example, **Content Analytics**).
3. Open **APIs & Services → Library**. Find and enable:
   - **YouTube Data API v3**
   - **YouTube Analytics API**
4. Open **Google Auth Platform** (or **APIs & Services → OAuth consent screen**, depending on the console layout). Set up the app details.
5. Choose audience **External** and add the channel owner's Google account as a test user. Then, under **Audience**, select **Publish app** so the status is **In production**. In **Testing** mode, Google expires the sign-in after seven days. A personal app doesn't need to be submitted for verification. Google shows an "unverified app" warning at sign-in instead.

### 2. Create a Desktop OAuth file

1. In Google Cloud, open **APIs & Services → Credentials**.
2. Select **Create credentials → OAuth client ID**.
3. Choose **Desktop app**, give it a recognizable name, and create it.
4. Download the JSON file. Keep it private.
5. In the app **Settings → Connections → YouTube**, choose the downloaded JSON file. The file is stored in Windows Credential Manager; the app does not put it in the project folder.
6. Select **Connect YouTube**. A Google browser window opens. Sign in, choose the intended channel, and approve the read-only access.
7. Return to the app. The status should show **Connected**.

Google may show an unverified-app warning for a personal app. Only continue if you created the Google Cloud project and recognize the app. If you did not create it, cancel.

The app requests `youtube.readonly` and `yt-analytics.readonly`. It does not request permission to upload, edit, or delete videos. See Google's [Desktop app OAuth guide](https://developers.google.com/identity/protocols/oauth2/native-app) for details.

## Connect Instagram

Instagram analytics are accessed through Meta's Graph API. Meta requires a professional account linked to a Facebook Page.

### 1. Check the account link

1. In Instagram, make sure the account type is **Creator** or **Business**.
2. In Meta Business Suite or the account's linked-account settings, connect it to a Facebook Page that you manage.
3. Confirm that your Facebook profile has the Page tasks needed to view its Instagram account and insights.

### 2. Create or select a Meta app and create a token

1. Open [Meta for Developers](https://developers.facebook.com/) and sign in with the Facebook profile that manages the Page.
2. Create an app for your own business/use, or select an app you control. Complete any account verification Meta requires.
3. Open [Graph API Explorer](https://developers.facebook.com/tools/explorer/). Select your app and the `graph.facebook.com` API.
4. Generate a **User Token** with these permissions:
   - `instagram_basic`
   - `instagram_manage_insights`
   - `pages_show_list`
   - `pages_read_engagement`
5. Select the Facebook Page and Instagram account when Meta asks which assets to include.
6. If you also want Instagram comment text, add `instagram_manage_comments` if Meta makes it available for your app. Comment access is optional and may require additional Meta approval.
7. Use Meta's **Access Token Debugger** to extend the User Token where available. In Graph API Explorer, request:
   `me/accounts?fields=name,access_token,instagram_business_account`
8. Find the Page connected to your Instagram account and copy that Page's `access_token`.
9. In the app **Settings → Connections → Instagram**, paste the Page token and select **Connect**. The app checks that the token can find the linked Instagram account before saving it.

Meta may change the names and availability of permissions. If a permission is missing or Meta rejects the request, use the app's own roles and assets first, then consult the [Instagram API with Facebook Login documentation](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-facebook-login). Do not use a token from an app you do not control.

Tokens can be revoked or expire. If Instagram stops syncing, create a replacement token and use **Replace connection** in the app's Settings → Connections.

## Optional: YouTube comments

The YouTube OAuth connection is read-only and does not request comment-writing permissions. To read comments, the app uses a separate API key:

1. In the Google Cloud project used for YouTube, open **APIs & Services → Credentials → Create credentials → API key**.
2. Open the key's settings and restrict it to **YouTube Data API v3**.
3. Copy the key into **Settings → Connections → YouTube comments** and select **Connect**.

This key is optional. Do not add a website/referrer restriction; the app runs as a local Windows app. Keep the API restriction enabled.

## Optional: AI insights

1. Create an API key in the [Anthropic Console](https://console.anthropic.com/settings/keys).
2. Add billing or a usage limit in Anthropic if required by the account.
3. Paste the key into **Settings → Connections → AI insights**. The app checks the key before storing it.

AI tags, post notes, monthly reviews, and comment-theme analysis send the relevant post text and analytics to Anthropic. API use is billed separately from a Claude subscription. Disconnect the key in Settings → Connections to stop AI features.

## Set your goals

Open **Settings → Goals** (the ⚙ button) and add targets for any of these: YouTube subscribers, YouTube watch hours (last 12 months, long-form), YouTube views or uploads in the last 28/30 days, Instagram followers, Instagram views in the last 28 days, median reel views, or Instagram posts in the last 30 days. A deadline is optional.

The app shows progress and pace on the Overview and in the game's quests. When you reach a goal, you get a Windows notification and a green banner, and you can set the next target in one click. Past goals stay in the goal history. The **Watch-hours runway** projection uses your YouTube watch-hours goal (4,000 hours if you haven't set one).

## First data refresh

1. Connect the accounts you want to use.
2. Select **Refresh data** from the dashboard. The first import loads 90 days of history and, with AI insights on, reads every existing post, so it can take 30–40 minutes. Later refreshes usually take 3–10 minutes.
3. Some older Instagram metrics may not be available because Meta limits the history it provides. Daily snapshots begin after the app is connected.
4. A sync failure appears in the dashboard and in `%LOCALAPPDATA%\content-analytics\logs`.

## Where your data is stored

- Tokens and OAuth credentials: Windows Credential Manager, under **Content-analytics**.
- Analytics database, logs, and backups: `%LOCALAPPDATA%\content-analytics`.
- Project source: this folder. It should not contain your database or credentials.

Use the **Disconnect** buttons in Settings → Connections to remove saved credentials. To remove local analytics and history, close the app and delete `%LOCALAPPDATA%\content-analytics`. This does not revoke tokens at Google, Meta, or Anthropic; revoke them in the provider's security settings if you no longer want the app to have access.

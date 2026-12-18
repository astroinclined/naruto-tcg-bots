# Naruto TCG Canada: news bot and product tracker

Two small bots for the Naruto TCG Canada Discord. GitHub Actions runs them every 15 minutes for free.

- **News bot** posts new articles from [naruto-cardgame.com](https://www.naruto-cardgame.com/en/news/article-list.php) and new videos from the official YouTube channel to **#game-news**.
- **Product tracker** checks Canadian game store websites and posts to **#product-alerts** when a Naruto card game product is newly listed, opens for pre-order, comes back in stock, or drops in price.

Both post through Discord webhooks, so they need no bot account and no server running. On their first run they remember what's already there and post nothing. After that, they only post what's new.

## Set it up (about 15 minutes)

You need the Discord server made and a free GitHub account.

### 1. Make two webhooks in Discord

1. In Discord, open **Server Settings → Integrations → Webhooks → New Webhook**.
2. Name it **Naruto TCG News**, set its channel to **#game-news**, and click **Copy Webhook URL**. Keep it somewhere private for step 3.
3. Make a second one named **Product Tracker** for **#product-alerts**, and copy its link too.

Treat these links like passwords: anyone who has one can post in that channel. If one leaks, delete the webhook and make a new one.

### 2. Put this folder on GitHub

1. On GitHub, click **New repository**. Name it, for example, `naruto-tcg-bots`.
2. **Public** is recommended: Actions are free with no limit, and nothing secret is in these files. **Private** works too, but change the schedule in `.github/workflows/bots.yml` to `*/30 * * * *` to stay within the 2,000 free minutes a month.
3. Upload every file in this folder, keeping the folders as they are, including `.github/workflows/bots.yml`.

### 3. Add the webhook links as secrets

In the repository, open **Settings → Secrets and variables → Actions**.

- Under **Secrets**, add `NEWS_WEBHOOK_URL` (the #game-news link) and `PRODUCT_WEBHOOK_URL` (the #product-alerts link).
- Optional, under **Variables**: add `PRODUCT_ROLE_ID` and `NEWS_ROLE_ID` to ping the **Product Alerts** and **Announcements** roles. To get a role's ID, turn on **User Settings → Advanced → Developer Mode**, then right-click the role in **Server Settings → Roles** and choose **Copy Role ID**. If pings don't notify anyone, turn on **Allow anyone to @mention this role** for that role.

GitHub keeps secrets encrypted and hides them in logs. The bots never print them.

### 4. Turn it on and test it

1. Open the **Actions** tab and enable workflows if GitHub asks.
2. Click **News and product alerts → Run workflow**, tick **Post a 'connected' message to both channels**, and run it.
3. Within a minute, both channels should show a "Connected" message. From then on it runs every 15 minutes by itself.

The first run posts nothing, so #game-news starts empty. To fill it, run the workflow again with **Also post the latest articles and videos again** set to a number, such as 5. That posts the 5 latest articles and the 5 latest videos once, without pinging anyone.

## Changing what it watches

Everything is in [`config.toml`](config.toml). Edit it on GitHub with the pencil icon.

- **Add a store:** copy a `[[stores]]` block and change the name and domain. The store's site has to run on Shopify, which most game stores do. To check, open `https://STORE-DOMAIN/search/suggest.json?q=naruto` in a browser. If you see text starting with `{"resources"`, it works.
- **Too many wrong products:** add words to `exclude`.
- **Missing real products:** add words from their titles to `game_words`, or add their vendor to `trusted_vendors`.

## What it can't do

- Best Buy, Walmart, Amazon and EB Games block automated checks and forbid them in their terms, so they aren't included.
- X and Instagram charge for automated access, so posts there aren't picked up. Most also appear on the official site or YouTube.
- Store search returns up to 10 products per search term. If a store lists many Naruto products, add its Naruto collection as `collection = "..."` so the tracker sees all of them.

## If something breaks

If a source fails 8 runs in a row (about 2 hours), the run is marked failed and GitHub emails the repository owner. The log under **Actions** says which source and why. The usual cause is a website changing its layout.

To test on a computer without posting anything:

```powershell
$env:DRY_RUN = "1"; $env:STATE_DIR = "test-state"; python bots/run.py
```

"""Runs the news bot and the product tracker once. GitHub Actions calls this every 15 minutes.

Environment:
  NEWS_WEBHOOK_URL, PRODUCT_WEBHOOK_URL  Discord webhook links (GitHub secrets)
  NEWS_ROLE_ID, PRODUCT_ROLE_ID          optional role to ping (GitHub variables)
  TEST_POST=true                         post a "connected" message to each channel
  CATCH_UP=N                             first post the latest N articles and N videos again, without a ping
  DRY_RUN=1                              print posts instead of sending them
"""
import os
import sys
import tomllib
from datetime import date

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import news  # noqa: E402
import products  # noqa: E402
from common import ROOT, Poster, load_state, save_state  # noqa: E402


def main():
    cfg = tomllib.loads((ROOT / "config.toml").read_text(encoding="utf-8"))
    limit = cfg["limits"]["max_posts_per_run"]
    stores = cfg["stores"]

    news_poster = Poster("NEWS_WEBHOOK_URL", "Naruto TCG News", role_env="NEWS_ROLE_ID")
    product_poster = Poster("PRODUCT_WEBHOOK_URL", "Product Tracker", role_env="PRODUCT_ROLE_ID")

    if os.environ.get("TEST_POST") == "true":
        if news_poster.ready:
            news_poster.send("Connected. Watching naruto-cardgame.com news and the official YouTube channel.")
        if product_poster.ready:
            names = ", ".join(s["name"] for s in stores)
            product_poster.send(f"Connected. Watching {len(stores)} stores: {names}.")

    errors, checked = {}, []
    # A bot without its webhook is skipped, so nothing is marked as seen before it can post.
    if news_poster.ready:
        catch_up = _count(os.environ.get("CATCH_UP"), most=10)
        if catch_up:
            quiet = Poster("NEWS_WEBHOOK_URL", "Naruto TCG News")  # no role, so no ping
            errors.update(news.catch_up(cfg["news"], quiet, catch_up))
        errors.update(news.run(cfg["news"], news_poster, limit))
        checked += news.sources()
    else:
        print("NEWS_WEBHOOK_URL isn't set, so the news bot is skipped.")
    if product_poster.ready:
        errors.update(products.run(cfg["products"], stores, product_poster, limit))
        checked += products.sources(stores)
    else:
        print("PRODUCT_WEBHOOK_URL isn't set, so the product tracker is skipped.")

    # Count failures in a row per source, so a single hiccup doesn't raise an alarm.
    health = load_state("health", {"failures": {}})
    failures = health.setdefault("failures", {})
    for source in checked:
        if source in errors:
            failures[source] = failures.get(source, 0) + 1
            print(f"WARNING {source}: {errors[source]}")
        else:
            failures.pop(source, None)
    # A weekly heartbeat keeps GitHub from pausing the schedule on a quiet repository.
    today = date.today().isoformat()
    last = health.get("heartbeat")
    if not last or (date.fromisoformat(today) - date.fromisoformat(last)).days >= 7:
        health["heartbeat"] = today
    save_state("health", health)

    broken = {s: n for s, n in failures.items() if n >= cfg["limits"]["alert_after_failures"]}
    if broken:
        print("These sources have failed many runs in a row:")
        for source, count in broken.items():
            print(f"  {source}: {count} runs")
        sys.exit(1)


def _count(value, most):
    try:
        return max(0, min(int(float(value or 0)), most))
    except ValueError:
        return 0


if __name__ == "__main__":
    main()

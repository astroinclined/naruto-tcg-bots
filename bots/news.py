"""News bot: new articles on naruto-cardgame.com and new videos on the official YouTube channel."""
import html
import re
import xml.etree.ElementTree as ET
from urllib.parse import urljoin

from common import BLUE, ORANGE, http_get, load_state, save_state

ITEM = re.compile(r'<li class="newsListItem[^"]*"[^>]*>(.*?)</li>', re.S)
ATOM = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}
KEEP_IDS = 300


def _grab(pattern, text):
    match = re.search(pattern, text, re.S)
    return html.unescape(re.sub(r"\s+", " ", match.group(1))).strip() if match else ""


def official_items(cfg):
    page = http_get(cfg["official_list_url"]).decode("utf-8", "replace")
    base = cfg["official_base_url"]
    items = []
    for block in ITEM.findall(page):
        href = _grab(r'<a[^>]*href="([^"]+)"', block)
        title = _grab(r'class="cardTitle"[^>]*>(.*?)</', block)
        if not href or not title:
            continue
        image = _grab(r'<img[^>]*src="([^"]+)"', block)
        url = urljoin(base, href)
        items.append({
            "id": url,
            "url": url,
            "title": title,
            "category": _grab(r'class="category"[^>]*>(.*?)</', block).capitalize(),
            "date": _grab(r'<time[^>]*datetime="([^"]+)"', block),
            "image": urljoin(base, image) if image else None,
        })
    if not items:
        raise RuntimeError("found no news items; the page layout may have changed")
    return items  # newest first, as on the site


def youtube_items(cfg):
    feed = http_get(f"https://www.youtube.com/feeds/videos.xml?channel_id={cfg['youtube_channel_id']}")
    root = ET.fromstring(feed)
    items = []
    for entry in root.findall("a:entry", ATOM):
        video = entry.findtext("yt:videoId", namespaces=ATOM)
        if not video:
            continue
        items.append({
            "id": f"yt:{video}",
            "url": f"https://www.youtube.com/watch?v={video}",
            "title": entry.findtext("a:title", namespaces=ATOM) or "New video",
            "date": (entry.findtext("a:published", namespaces=ATOM) or "")[:10],
        })
    return items  # newest first


def official_message(poster, item, lead="New on the official NARUTO CARD GAME site"):
    embed = {
        "title": item["title"][:256],
        "url": item["url"],
        "description": " · ".join(x for x in (item["category"], item["date"]) if x),
        "color": ORANGE,
        "footer": {"text": "naruto-cardgame.com"},
    }
    if item.get("image"):
        embed["image"] = {"url": item["image"]}
    return poster.ping() + lead, [embed]


def youtube_message(poster, item, lead="New video on the official channel"):
    # A bare YouTube link makes Discord show the video player.
    return f"{poster.ping()}{lead}: **{item['title']}**\n{item['url']}", None


SOURCES = {
    "news/official site": (official_items, official_message),
    "news/youtube": (youtube_items, youtube_message),
}
# Wording for catch-up posts, which aren't new.
CATCH_UP_LEADS = {
    "news/official site": "From the official NARUTO CARD GAME site",
    "news/youtube": "From the official channel",
}


def catch_up(cfg, poster, count):
    """Posts the latest `count` items from each source, oldest first, even if already seen.

    For filling an empty channel by hand. Give it a poster with no role, so nobody is pinged.
    Returns {source: error} for sources that failed.
    """
    state = load_state("news", {})
    errors = {}
    for name, (fetch, build) in SOURCES.items():
        try:
            items = fetch(cfg)
        except Exception as err:
            errors[name] = str(err)
            continue
        seen = state.setdefault(name, [i["id"] for i in items])
        posted = 0
        for item in reversed(items[:count]):
            content, embeds = build(poster, item, CATCH_UP_LEADS[name])
            if not poster.send(content, embeds):
                break
            posted += 1
            if item["id"] not in seen:  # so the regular check doesn't post it again
                seen.append(item["id"])
        state[name] = seen[-KEEP_IDS:]
        print(f"{name}: caught up with the latest {posted}")
    save_state("news", state)
    return errors


def run(cfg, poster, max_posts):
    """Returns {source: error} for sources that failed."""
    state = load_state("news", {})
    errors = {}
    for name, (fetch, build) in SOURCES.items():
        try:
            items = fetch(cfg)
        except Exception as err:  # one broken source shouldn't stop the others
            errors[name] = str(err)
            continue
        seen = state.get(name)
        if seen is None:
            # First run: remember what's already there instead of posting it all.
            state[name] = [i["id"] for i in items]
            print(f"{name}: first run, remembered {len(items)} existing items without posting")
            continue
        new = [i for i in items if i["id"] not in seen]
        posted = 0
        for item in reversed(new):  # oldest first
            if posted >= max_posts:
                print(f"{name}: {len(new) - posted} more waiting for the next run")
                break
            content, embeds = build(poster, item)
            if not poster.send(content, embeds):
                break
            seen.append(item["id"])
            posted += 1
        state[name] = seen[-KEEP_IDS:]
        print(f"{name}: {len(items)} items checked, {posted} posted")
    save_state("news", state)
    return errors


def sources():
    return list(SOURCES)

"""Product tracker: new listings, pre-orders, restocks and price drops on Canadian Shopify stores."""
import json
import time
from datetime import datetime, timezone
from urllib.parse import quote

from common import BLUE, ORANGE, http_get, load_state, save_state

LABELS = {
    "preorder": "Pre-order open",
    "new": "New listing",
    "restock": "Back in stock",
    "price_drop": "Price drop",
}
GREEN = 0x2E9E5B


def _image(p):
    img = p.get("featured_image") or p.get("image")
    if isinstance(img, dict):
        img = img.get("url") or img.get("src")
    if isinstance(img, str) and img.startswith("//"):
        img = "https:" + img
    return img if isinstance(img, str) and img.startswith("http") else None


def _price(value):
    try:
        return round(float(value), 2)
    except (TypeError, ValueError):
        return None


def search_store(store, queries):
    """Everything the store's own search returns for our queries, keyed by product id."""
    domain = store["domain"]
    found = {}
    for query in queries:
        url = (f"https://{domain}/search/suggest.json?q={quote(query)}"
               "&resources%5Btype%5D=product&resources%5Blimit%5D=10")
        data = json.loads(http_get(url))
        for p in data.get("resources", {}).get("results", {}).get("products", []):
            tags = p.get("tags") or []
            found[str(p["id"])] = {
                "title": p.get("title", ""),
                "vendor": p.get("vendor") or "",
                "type": p.get("type") or p.get("product_type") or "",
                "tags": tags if isinstance(tags, list) else [tags],
                "url": f"https://{domain}/products/{p.get('handle', '')}",
                "available": bool(p.get("available")),
                "price": _price(p.get("price")),
                "image": _image(p),
            }
        time.sleep(1)  # be polite to small stores
    if store.get("collection"):
        url = f"https://{domain}/collections/{store['collection']}/products.json?limit=250"
        for p in json.loads(http_get(url)).get("products", []):
            variants = p.get("variants") or []
            prices = [x for x in (_price(v.get("price")) for v in variants) if x is not None]
            images = p.get("images") or []
            found[str(p["id"])] = {
                "title": p.get("title", ""),
                "vendor": p.get("vendor") or "",
                "type": p.get("product_type") or "",
                "tags": p.get("tags") or [],
                "url": f"https://{domain}/products/{p.get('handle', '')}",
                "available": any(v.get("available") for v in variants),
                "price": min(prices) if prices else None,
                "image": images[0].get("src") if images else None,
            }
    return found


def matches(p, rules):
    title = p["title"].lower()
    vendor = p["vendor"].lower()
    everything = " ".join([title, vendor, p["type"].lower()])
    if not all(word in title for word in rules["must_include"]):
        return False
    if any(word in everything for word in rules["exclude"]):
        return False
    return (any(v in vendor for v in rules["trusted_vendors"])
            or any(word in title for word in rules["game_words"]))


def is_preorder(p):
    text = " ".join([p["title"]] + [str(t) for t in p["tags"]]).lower()
    return any(w in text for w in ("pre-order", "preorder", "pre order"))


def event_for(p, old, drop_percent):
    if old is None:
        return "preorder" if is_preorder(p) else "new"
    if p["available"] and not old.get("available"):
        return "restock"
    if p["price"] and old.get("price") and p["price"] <= old["price"] * (1 - drop_percent / 100):
        return "price_drop"
    return None


def message(poster, store, p, old, event):
    price = f"${p['price']:.2f} CAD" if p["price"] is not None else "See store"
    if event == "price_drop" and old and old.get("price"):
        price += f" (was ${old['price']:.2f})"
    if is_preorder(p):
        status = "Pre-order"
    else:
        status = "In stock" if p["available"] else "Not available yet"
    embed = {
        "title": p["title"][:256],
        "url": p["url"],
        "color": {"restock": GREEN, "price_drop": BLUE}.get(event, ORANGE),
        "fields": [
            {"name": "Price", "value": price, "inline": True},
            {"name": "Status", "value": status, "inline": True},
            {"name": "Store", "value": store["name"], "inline": True},
        ],
        "footer": {"text": "Price and stock from the store's website. Check before you buy."},
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    if p.get("image"):
        embed["thumbnail"] = {"url": p["image"]}
    content = f"{poster.ping()}**{LABELS[event]}** at {store['name']}: {p['title']}"
    return content[:1900], [embed]


def snapshot(p):
    return {"title": p["title"], "available": p["available"], "price": p["price"], "url": p["url"]}


def run(cfg, stores, poster, max_posts):
    """Returns {source: error} for stores that failed."""
    state = load_state("products", {})
    errors = {}
    posted = 0
    for store in stores:
        name = f"store/{store['domain']}"
        try:
            found = search_store(store, cfg["queries"])
        except Exception as err:
            errors[name] = str(err)
            continue
        found = {k: p for k, p in found.items() if matches(p, cfg)}
        known = state.get(store["domain"])
        if known is None:
            # First run for this store: remember what's listed now instead of posting it all.
            state[store["domain"]] = {k: snapshot(p) for k, p in found.items()}
            print(f"{name}: first run, remembered {len(found)} matching products without posting")
            continue
        events = 0
        for key, p in found.items():
            old = known.get(key)
            event = event_for(p, old, cfg["min_price_drop_percent"])
            if event:
                if posted >= max_posts:
                    continue  # leave it unrecorded so it posts next run
                content, embeds = message(poster, store, p, old, event)
                if not poster.send(content, embeds):
                    continue
                posted += 1
                events += 1
            known[key] = snapshot(p)
        print(f"{name}: {len(found)} matching products, {events} posted")
    save_state("products", state)
    return errors


def sources(stores):
    return [f"store/{s['domain']}" for s in stores]

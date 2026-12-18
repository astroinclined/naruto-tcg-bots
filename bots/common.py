"""Shared helpers: fetching pages, remembering what was seen, posting to Discord."""
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATE_DIR = Path(os.environ.get("STATE_DIR") or ROOT / "state")
USER_AGENT = "NarutoTCGCanadaBot/1.0 (Discord community news and stock alerts)"
ORANGE = 0xF36F21
BLUE = 0x1C2B5A
WEBHOOK_PREFIXES = ("https://discord.com/api/webhooks/", "https://discordapp.com/api/webhooks/")


def http_get(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def load_state(name, default):
    path = STATE_DIR / f"{name}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return default


def save_state(name, data):
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    path = STATE_DIR / f"{name}.json"
    text = json.dumps(data, indent=1, sort_keys=True, ensure_ascii=False) + "\n"
    if not path.exists() or path.read_text(encoding="utf-8") != text:
        path.write_text(text, encoding="utf-8")


class Poster:
    """Posts to one Discord channel through its webhook.

    With DRY_RUN=1 it prints the message instead of sending it.
    The webhook link is never printed.
    """

    def __init__(self, env_name, username, role_env=None):
        self.env_name = env_name
        self.url = os.environ.get(env_name, "").strip()
        self.username = username
        self.role_id = (os.environ.get(role_env, "") if role_env else "").strip() or None
        self.dry_run = os.environ.get("DRY_RUN") == "1"
        if self.url and not self.url.startswith(WEBHOOK_PREFIXES):
            raise ValueError(f"{env_name} doesn't look like a Discord webhook link")

    @property
    def ready(self):
        return bool(self.url) or self.dry_run

    def ping(self):
        return f"<@&{self.role_id}> " if self.role_id else ""

    def send(self, content="", embeds=None):
        payload = {
            "username": self.username,
            "content": content,
            "embeds": embeds or [],
            # Only the configured role can be pinged; never @everyone or users.
            "allowed_mentions": {"parse": [], "roles": [self.role_id] if self.role_id else []},
        }
        if self.dry_run:
            print(f"[dry run -> {self.env_name}] {json.dumps(payload, ensure_ascii=False)[:700]}")
            return True
        body = json.dumps(payload).encode("utf-8")
        for _ in range(4):
            req = urllib.request.Request(
                self.url, data=body,
                headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
            )
            try:
                with urllib.request.urlopen(req, timeout=20):
                    time.sleep(1.2)  # stay well under Discord's webhook rate limit
                    return True
            except urllib.error.HTTPError as err:
                if err.code == 429:
                    try:
                        wait = float(json.loads(err.read()).get("retry_after", 2))
                    except Exception:
                        wait = 2.0
                    time.sleep(min(wait, 30) + 0.5)
                    continue
                print(f"Discord refused the post to {self.env_name}: HTTP {err.code} {err.read()[:200]!r}")
                return False
            except urllib.error.URLError as err:
                print(f"Couldn't reach Discord for {self.env_name}: {err.reason}")
                time.sleep(3)
        return False

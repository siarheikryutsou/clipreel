#!/usr/bin/env python3
"""ClipReel sync: downloads a Twitch channel's clips for the ClipReel overlay.

    python clipreel_sync.py --auth         # once: log in with Twitch (or the "Log in" button in the OBS script)
    python clipreel_sync.py                # sync clips (the OBS script runs this on OBS start)
    python clipreel_sync.py --game         # only refresh the channel's current category
    python clipreel_sync.py --set-secret   # only for your own Twitch application (see README, "Own application")

Standard library only, nothing to install.
"""
import datetime
import html
import http.server
import json
import logging
import os
import pathlib
import re
import secrets
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser

ROOT = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(ROOT, "config.json")
TOKENS_PATH = os.path.join(ROOT, "tokens.json")
DATA_DIR = os.path.join(ROOT, "data")                     # generated files the overlays read
DEFAULT_CLIPS_DIR = os.path.join(ROOT, "clips")
MANIFEST_PATH = os.path.join(DATA_DIR, "clips.js")        # clip list + channel name
GAME_PATH = os.path.join(DATA_DIR, "current_game.js")     # channel's current category
BADGES_PATH = os.path.join(DATA_DIR, "badges.js")         # chat badge images
OWNED_NAME = ".clipreel-owned.json"  # files we downloaded ourselves (only these are ever deleted)
LOG_PATH = os.path.join(ROOT, "sync.log")
LOCK_PATH = os.path.join(ROOT, "sync.lock")

API = "https://api.twitch.tv/helix"
OAUTH = "https://id.twitch.tv/oauth2"
SCOPES = "channel:manage:clips"  # required by GET /clips/downloads

# The shared ClipReel application (public client type: it has no secret, the Client ID is not a secret).
# Users log in with the device code flow, no app registration needed.
# To use your own application instead, set client_id (and client_secret for a confidential one) in config.json.
CLIPREEL_CLIENT_ID = "nwgtt5wlb26nkg4b1piaul587mnweb"

DEFAULTS = {
    "client_id": "",        # empty = the shared ClipReel application
    "client_secret": "",    # only for your own confidential application
    "clips_dir": "",        # where to keep clips; empty = ./clips
    "channel": "",          # channel login; empty = the authorized account
    "max_clips": 0,         # 0 = all clips, otherwise only the N most viewed
    "period_days": 0,       # 0 = all time, otherwise only clips from the last N days
    "min_views": 0,
    "max_duration": 60,     # seconds
    "redirect_port": 17563,
}

log = logging.getLogger("clipreel")


class SyncError(Exception):
    pass


# ---------- infrastructure ----------

def setup_logging():
    if os.path.exists(LOG_PATH) and os.path.getsize(LOG_PATH) > 1_000_000:
        os.replace(LOG_PATH, LOG_PATH + ".old")
    log.setLevel(logging.INFO)
    fh = logging.FileHandler(LOG_PATH, encoding="utf-8")
    fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(fh)
    if sys.stdout is not None:  # pythonw has no stdout
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sh = logging.StreamHandler(sys.stdout)
        sh.setFormatter(logging.Formatter("%(message)s"))
        log.addHandler(sh)


def load_config():
    """config.json is optional: without it the defaults and the shared ClipReel application are used."""
    cfg = dict(DEFAULTS)
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, encoding="utf-8") as f:
            cfg.update(json.load(f))
    if not cfg["client_id"]:
        if cfg["client_secret"]:
            raise SyncError("config.json has client_secret but no client_id.")
        cfg["client_id"] = CLIPREEL_CLIENT_ID
    if not cfg["client_id"]:
        raise SyncError("No Client ID: set client_id in config.json (see README, \"Own application\").")
    return cfg


def write_json_atomic(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def write_js_atomic(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)


def acquire_lock():
    try:
        fd = os.open(LOCK_PATH, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        if time.time() - os.path.getmtime(LOCK_PATH) < 30 * 60:
            return False
        os.remove(LOCK_PATH)  # stale lock from a crashed run
        fd = os.open(LOCK_PATH, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    os.write(fd, str(os.getpid()).encode())
    os.close(fd)
    return True


def http_json(method, url, params=None, form=None, headers=None):
    if params:
        url += "?" + urllib.parse.urlencode(params, doseq=True)
    body = urllib.parse.urlencode(form).encode() if form is not None else None
    req = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


# ---------- OAuth ----------

def redirect_uri(cfg):
    return f"http://localhost:{cfg['redirect_port']}/callback"


def save_tokens(resp, client_id):
    write_json_atomic(TOKENS_PATH, {
        "client_id": client_id,  # tokens only work with the application that issued them
        "access_token": resp["access_token"],
        "refresh_token": resp["refresh_token"],
        "expires_at": time.time() + int(resp.get("expires_in", 0)),
    })


def http_error_message(e):
    try:
        return json.loads(e.read().decode("utf-8", "replace")).get("message", "")
    except Exception:
        return ""


def authorize(cfg):
    if cfg["client_secret"]:
        authorize_code_flow(cfg)
    else:
        authorize_device_flow(cfg)


def authorize_device_flow(cfg):
    """Device code flow: Twitch shows a code, the user confirms it at twitch.tv/activate. No secret, no redirect."""
    dev = http_json("POST", OAUTH + "/device", form={"client_id": cfg["client_id"], "scopes": SCOPES})
    print("Log in to Twitch with the account that owns the channel and click Authorize.")
    print(f"If the browser did not open, go to {dev['verification_uri']} and enter the code: {dev['user_code']}")
    log.info("Waiting for Twitch login, code %s", dev["user_code"])
    webbrowser.open(dev["verification_uri"])
    interval = max(1, int(dev.get("interval", 5)))
    deadline = time.time() + int(dev.get("expires_in", 1800))
    while time.time() < deadline:
        time.sleep(interval)
        try:
            resp = http_json("POST", OAUTH + "/token", form={
                "client_id": cfg["client_id"],
                "scopes": SCOPES,
                "device_code": dev["device_code"],
                "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
            })
        except urllib.error.HTTPError as e:
            msg = http_error_message(e)
            if msg == "authorization_pending":
                continue
            if msg == "slow_down":
                interval += 5
                continue
            raise SyncError(f"Login failed: {msg or e.code}")
        save_tokens(resp, cfg["client_id"])
        log.info("Logged in, tokens saved to tokens.json")
        return
    raise SyncError("Login timed out: the code expired, run the login again")


def authorize_code_flow(cfg):
    """Own confidential application: authorization code flow, opens the browser and catches the redirect on localhost."""
    state = secrets.token_urlsafe(16)
    result = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path != "/callback":
                self.send_response(404)
                self.end_headers()
                return
            q = urllib.parse.parse_qs(parsed.query)
            if q.get("state", [""])[0] != state:
                result["error"] = "state mismatch"
            elif "code" in q:
                result["code"] = q["code"][0]
            else:
                result["error"] = q.get("error_description", q.get("error", ["unknown error"]))[0]
            msg = "Done! You can close this tab." if "code" in result else "Error: " + result["error"]
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(f"<h2 style='font-family:sans-serif'>{html.escape(msg)}</h2>".encode())

        def log_message(self, *args):
            pass

    server = http.server.HTTPServer(("127.0.0.1", cfg["redirect_port"]), Handler)
    server.timeout = 2
    url = OAUTH + "/authorize?" + urllib.parse.urlencode({
        "client_id": cfg["client_id"],
        "redirect_uri": redirect_uri(cfg),
        "response_type": "code",
        "scope": SCOPES,
        "state": state,
        "force_verify": "true",
    })
    print("Opening the browser to log in to Twitch. If it did not open, go to:\n" + url)
    webbrowser.open(url)
    deadline = time.time() + 300
    while not result and time.time() < deadline:
        server.handle_request()
    server.server_close()
    if "code" not in result:
        raise SyncError("Authorization failed: " + result.get("error", "timed out after 5 minutes"))

    resp = http_json("POST", OAUTH + "/token", form={
        "client_id": cfg["client_id"],
        "client_secret": cfg["client_secret"],
        "code": result["code"],
        "grant_type": "authorization_code",
        "redirect_uri": redirect_uri(cfg),
    })
    save_tokens(resp, cfg["client_id"])
    log.info("Authorized, tokens saved to tokens.json")


NEED_LOGIN = "log in again: the \"Log in to Twitch\" button in the OBS script, or python clipreel_sync.py --auth"


def refresh_tokens(cfg, tokens):
    # Refresh tokens of a public application are one-time and expire 30 days after they are issued;
    # every refresh issues a new one, so running OBS at least once a month keeps the login alive.
    form = {"client_id": cfg["client_id"], "grant_type": "refresh_token", "refresh_token": tokens["refresh_token"]}
    if cfg["client_secret"]:
        form["client_secret"] = cfg["client_secret"]
    try:
        resp = http_json("POST", OAUTH + "/token", form=form)
    except urllib.error.HTTPError as e:
        raise SyncError(f"Could not refresh the Twitch login ({e.code}): {NEED_LOGIN}")
    save_tokens(resp, cfg["client_id"])
    return load_tokens()


def load_tokens():
    if not os.path.exists(TOKENS_PATH):
        raise SyncError("Not logged in to Twitch yet: use the \"Log in to Twitch\" button in the OBS script, "
                        "or run python clipreel_sync.py --auth")
    with open(TOKENS_PATH, encoding="utf-8") as f:
        return json.load(f)


class Twitch:
    def __init__(self, cfg):
        self.cfg = cfg
        self.tokens = load_tokens()
        if self.tokens.get("client_id", cfg["client_id"]) != cfg["client_id"]:
            raise SyncError(f"The Twitch application has changed since the last login: {NEED_LOGIN}")
        if self.tokens.get("expires_at", 0) - 60 < time.time():
            self.tokens = refresh_tokens(cfg, self.tokens)

    def get(self, path, params):
        for attempt in range(2):
            headers = {
                "Authorization": "Bearer " + self.tokens["access_token"],
                "Client-Id": self.cfg["client_id"],
            }
            try:
                return http_json("GET", API + path, params=params, headers=headers)
            except urllib.error.HTTPError as e:
                if e.code == 401 and attempt == 0:
                    self.tokens = refresh_tokens(self.cfg, self.tokens)
                    continue
                if e.code == 429 and attempt == 0:
                    reset = float(e.headers.get("Ratelimit-Reset", time.time() + 5))
                    time.sleep(max(1, reset - time.time()))
                    continue
                detail = e.read().decode("utf-8", "replace")[:300]
                raise SyncError(f"Twitch API {path}: {e.code} {detail}")


# ---------- sync ----------

SAFE_ID = re.compile(r"[^A-Za-z0-9_-]")


def clip_filename(clip_id):
    return SAFE_ID.sub("_", clip_id) + ".mp4"


def rfc3339(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def fetch_top_clips(tw, broadcaster_id):
    cfg = tw.cfg
    params = {"broadcaster_id": broadcaster_id, "first": 100}
    if cfg["period_days"] > 0:
        now = datetime.datetime.now(datetime.timezone.utc)
        params["started_at"] = rfc3339(now - datetime.timedelta(days=cfg["period_days"]))
        params["ended_at"] = rfc3339(now)

    limit = cfg["max_clips"]
    picked = []
    while not limit or len(picked) < limit:
        resp = tw.get("/clips", params)
        page = resp.get("data", [])
        for c in page:  # sorted by view count, descending
            if c["view_count"] < cfg["min_views"]:
                return picked
            if c["duration"] <= cfg["max_duration"]:
                picked.append(c)
                if limit and len(picked) >= limit:
                    break
        cursor = resp.get("pagination", {}).get("cursor")
        if not page or not cursor:
            break
        params["after"] = cursor
    return picked


def fetch_game_names(tw, game_ids):
    """game_id -> game name (GET /helix/games, up to 100 ids per request)."""
    ids = sorted(i for i in game_ids if i)
    names = {}
    for k in range(0, len(ids), 100):
        try:
            data = tw.get("/games", {"id": ids[k:k + 100]})["data"]
        except SyncError as e:  # clips still play without game names
            log.warning("Could not get game names: %s", e)
            break
        names.update({g["id"]: g["name"] for g in data})
    return names


def download_urls(tw, editor_id, broadcaster_id, clip_ids):
    urls = {}
    for i in range(0, len(clip_ids), 10):  # at most 10 ids per request
        resp = tw.get("/clips/downloads", {
            "editor_id": editor_id,
            "broadcaster_id": broadcaster_id,
            "clip_id": clip_ids[i:i + 10],
        })
        for d in resp.get("data", []):
            if d.get("landscape_download_url"):
                urls[d["clip_id"]] = d["landscape_download_url"]
    return urls


def download_file(url, dest):
    tmp = dest + ".part"
    req = urllib.request.Request(url, headers={"User-Agent": "clipreel-sync"})
    with urllib.request.urlopen(req, timeout=120) as r, open(tmp, "wb") as f:
        shutil.copyfileobj(r, f, 1 << 20)
    os.replace(tmp, dest)


def download_with_ytdlp(clip_url, dest):
    exe = shutil.which("yt-dlp")
    if not exe:
        return False
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    r = subprocess.run([exe, "-q", "--no-part", "-f", "mp4/best", "-o", dest, clip_url],
                       creationflags=flags, timeout=300)
    return r.returncode == 0 and os.path.exists(dest)


def load_owned(clips_dir):
    path = os.path.join(clips_dir, OWNED_NAME)
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return set(json.load(f))
    return set()


def save_owned(clips_dir, names):
    write_json_atomic(os.path.join(clips_dir, OWNED_NAME), sorted(names))


def write_manifest(entries, channel):
    write_js_atomic(MANIFEST_PATH,
                    "// Generated by clipreel_sync.py, do not edit.\n"
                    "window.CLIPREEL_CHANNEL = " + json.dumps(channel) + ";\n"
                    "window.CLIPREEL_CLIPS = " + json.dumps(entries, ensure_ascii=False, indent=1) + ";\n")


def get_accounts(tw, cfg):
    """(authorized account, channel whose clips we download)."""
    me = tw.get("/users", {})["data"][0]
    if cfg["channel"] and cfg["channel"].lower() != me["login"].lower():
        users = tw.get("/users", {"login": cfg["channel"]})["data"]
        if not users:
            raise SyncError(f"Channel {cfg['channel']} not found")
        return me, users[0]
    return me, me


def update_current_game(tw, broadcaster_id):
    """Writes the channel's current category to data/current_game.js (works offline too: last category set)."""
    ch = tw.get("/channels", {"broadcaster_id": broadcaster_id})["data"][0]
    game = {"id": ch.get("game_id", ""), "name": ch.get("game_name", "")}
    text = ("// Generated by clipreel_sync.py: the channel's current category.\n"
            "window.CLIPREEL_GAME = " + json.dumps(game, ensure_ascii=False) + ";\n")
    old = None
    if os.path.exists(GAME_PATH):
        with open(GAME_PATH, encoding="utf-8") as f:
            old = f.read()
    if text != old:
        write_js_atomic(GAME_PATH, text)
        log.info("Channel category: %s", game["name"] or "(not set)")


def update_badges(tw, broadcaster_id):
    """Chat badge images (VIP, moderator, subscriber...) for chat.html: {set_id: {version: {url, title}}}.
    Global badges first, the channel's own badges on top."""
    badges = {}
    for path, params in (("/chat/badges/global", {}), ("/chat/badges", {"broadcaster_id": broadcaster_id})):
        for s in tw.get(path, params)["data"]:
            vers = badges.setdefault(s["set_id"], {})
            for v in s["versions"]:
                vers[v["id"]] = {"url": v["image_url_2x"], "title": v.get("title", "")}
    write_js_atomic(BADGES_PATH,
                    "// Generated by clipreel_sync.py: Twitch chat badges.\n"
                    "window.CLIPREEL_BADGES = " + json.dumps(badges, ensure_ascii=False) + ";\n")


def game_only():
    cfg = load_config()
    tw = Twitch(cfg)
    _, broadcaster = get_accounts(tw, cfg)
    update_current_game(tw, broadcaster["id"])


def sync():
    cfg = load_config()
    tw = Twitch(cfg)
    clips_dir = os.path.abspath(cfg["clips_dir"] or DEFAULT_CLIPS_DIR)
    os.makedirs(clips_dir, exist_ok=True)
    owned = load_owned(clips_dir)
    log.info("Clips folder: %s", clips_dir)

    me, broadcaster = get_accounts(tw, cfg)
    log.info("Channel: %s", broadcaster["login"])
    try:
        update_current_game(tw, broadcaster["id"])
    except SyncError as e:  # clips are still downloaded without the category
        log.warning("Could not get the category: %s", e)
    try:
        update_badges(tw, broadcaster["id"])
    except SyncError as e:  # chat works without badges
        log.warning("Could not get chat badges: %s", e)

    clips = fetch_top_clips(tw, broadcaster["id"])
    log.info("Clips selected: %d", len(clips))
    games = fetch_game_names(tw, {c.get("game_id") for c in clips})

    missing = [c for c in clips if not os.path.exists(os.path.join(clips_dir, clip_filename(c["id"])))]
    urls = download_urls(tw, me["id"], broadcaster["id"], [c["id"] for c in missing]) if missing else {}

    def build_entries():
        entries, keep = [], set()
        for c in clips:
            name = clip_filename(c["id"])
            path = os.path.join(clips_dir, name)
            if os.path.exists(path):
                keep.add(name)
                entries.append({
                    "file": name,
                    "path": pathlib.Path(path).as_posix(),  # the overlay builds the URL itself (OBS: http://absolute/...)
                    "title": c["title"],
                    "creator": c["creator_name"],
                    "game": games.get(c.get("game_id"), ""),
                    "game_id": c.get("game_id", ""),
                    "views": c["view_count"],
                    "duration": c["duration"],
                    "created_at": c["created_at"],
                    "url": c["url"],
                })
        return entries, keep

    if missing:
        log.info("Downloading %d new clips", len(missing))
    done = 0
    for c in missing:
        if os.path.exists(LOCK_PATH):
            os.utime(LOCK_PATH)  # a long first sync keeps its lock fresh, so a second run does not start in parallel
        dest = os.path.join(clips_dir, clip_filename(c["id"]))
        try:
            if c["id"] in urls:
                download_file(urls[c["id"]], dest)
            elif not download_with_ytdlp(c["url"], dest):
                log.warning("No download link (install yt-dlp): %s (%s)", c["title"], c["url"])
                continue
            owned.add(clip_filename(c["id"]))
            save_owned(clips_dir, owned)
            log.info("Downloaded: %s", c["title"])
            done += 1
            if done % 10 == 0:  # the overlay can start playing before a long first sync is over
                write_manifest(build_entries()[0], broadcaster["login"])
        except Exception as e:  # one broken clip must not stop the whole sync
            log.warning("Download failed %s: %s", c["url"], e)
            for p in (dest, dest + ".part"):
                if os.path.exists(p):
                    os.remove(p)

    entries, keep = build_entries()

    # Delete clips that dropped out of the top, but only the ones we downloaded ourselves
    for name in sorted(owned - keep):
        for p in (os.path.join(clips_dir, name), os.path.join(clips_dir, name + ".part")):
            if os.path.exists(p):
                os.remove(p)
        owned.discard(name)
        log.info("Removed: %s", name)
    save_owned(clips_dir, owned)

    write_manifest(entries, broadcaster["login"])
    log.info("Done: %d clips in the overlay", len(entries))


def set_secret():
    """Hidden input of the Client Secret, saved to config.json."""
    import getpass
    cfg = DEFAULTS.copy()
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, encoding="utf-8") as f:
            cfg.update(json.load(f))
    secret = getpass.getpass("Paste the Client Secret (input is hidden) and press Enter: ").strip()
    if not secret:
        print("Empty, nothing saved.")
        return 1
    cfg["client_secret"] = secret
    write_json_atomic(CONFIG_PATH, cfg)
    print(f"Secret saved to config.json ({len(secret)} characters).")
    return 0


def main():
    if "--set-secret" in sys.argv:
        if sys.stdout is not None:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        return set_secret()
    setup_logging()
    try:
        if "--game" in sys.argv:  # quick request
            if os.path.exists(LOCK_PATH) and time.time() - os.path.getmtime(LOCK_PATH) < 30 * 60:
                return 0  # a full sync is running and will refresh the category itself
            game_only()
            return 0
        if "--auth" in sys.argv:
            authorize(load_config())
            if not acquire_lock():
                return 0
            try:
                sync()
            finally:
                os.remove(LOCK_PATH)
            return 0
        if not acquire_lock():
            log.info("A sync is already running, exiting")
            return 0
        try:
            sync()
        finally:
            os.remove(LOCK_PATH)
        return 0
    except SyncError as e:
        log.error("%s", e)
    except Exception:
        log.exception("Unexpected error")
    return 1


if __name__ == "__main__":
    sys.exit(main())

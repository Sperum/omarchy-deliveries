"""What every service shares: safe parsing, requests, the keyring and signing in.

Services use it as `kit.something`, so tests can stand in for the network.
"""
import base64
import fcntl
import glob
import json
import math
import os
import re
import select
import shutil
import signal
import sqlite3
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta

APP = "omarchy-deliveries"
AGENT = "omarchy-deliveries/1.6"
MAX_BYTES = 2 * 1024 * 1024
MAX_ORDERS = 5
CACHE_SECONDS = 8          # one bar per monitor asks; only the first goes online
DELIVERED_SECONDS = 600    # how long a finished order stays on the card
LOST_SECONDS = 3600        # and one whose session ended, since it was last seen
CLOSE_METRES = 400
SIGN_IN_SECONDS = 600
TIME_CHANGE = 5 * 60      # an arrival time that moves less is not worth a notification
IDLE_POLL, ACTIVE_POLL, COURIER_POLL, ERROR_POLL = 120, 30, 15, 120

STATE_DIR = os.path.join(
    os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"), "omarchy")
RUN_DIR = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or STATE_DIR, APP)
CONNECTED = os.path.join(STATE_DIR, "deliveries-connected.json")
PARCELS = os.path.join(STATE_DIR, "deliveries-parcels.json")
LANGUAGE = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "omarchy", "language")
CACHE = os.path.join(RUN_DIR, "cache.json")
ENDED = ("delivered", "cancelled", "returned")


class AuthError(Exception):
    """The service no longer accepts the saved session."""


class ServiceError(Exception):
    """A passing failure: network, rate limit, or an unexpected answer."""


class NotFound(ServiceError):
    """The service answered that it does not know this."""


# ---------------------------------------------------------------- helpers

def clean(value, limit=80):
    """Plain, bounded, single-line text with nothing that reads as markup."""
    if not isinstance(value, (str, int)) or isinstance(value, bool):
        return ""
    text = "".join(c if c.isprintable() else " " for c in str(value))
    text = text.replace("<", "‹").replace(">", "›")
    return re.sub(r"\s+", " ", text).strip()[:limit]


def dig(value, *path):
    for key in path:
        value = value.get(key) if isinstance(value, dict) else None
    return value


def epoch_ms(value):
    """Wolt writes dates as {"$date": ms}; ISO strings are accepted too."""
    if isinstance(value, dict):
        value = value.get("$date")
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp() * 1000
        except ValueError:
            return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return int(value) if 1.5e12 < value < 5e12 else None


def lon_lat(value):
    """[lon, lat], possibly wrapped in GeoJSON `coordinates` once or twice."""
    for _ in range(3):
        if isinstance(value, dict):
            value = value.get("coordinates")
    if not isinstance(value, list) or len(value) != 2:
        return None
    if any(isinstance(n, bool) or not isinstance(n, (int, float)) for n in value):
        return None
    lon, lat = value
    return (lon, lat) if abs(lon) <= 180 and abs(lat) <= 90 else None


def metres(a, b):
    p1, p2 = math.radians(a[1]), math.radians(b[1])
    h = (math.sin((p2 - p1) / 2) ** 2
         + math.cos(p1) * math.cos(p2) * math.sin(math.radians(b[0] - a[0]) / 2) ** 2)
    return round(2 * 6371000 * math.asin(math.sqrt(min(1, h))))


def write_json(path, value):
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    temporary = f"{path}.{os.getpid()}"
    with os.fdopen(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as file:
        json.dump(value, file)
    os.replace(temporary, path)


def read_json(path):
    try:
        with open(path) as file:
            value = json.load(file)
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def session_value(cookie):
    """Sites store a token bare, or as a URL-encoded quoted string."""
    return urllib.parse.unquote(cookie or "").strip().strip('"')


def jwt_expiry(token):
    """When a token ends. Read only to know when to ask for a new sign-in."""
    try:
        body = token.split(".")[1]
        expiry = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4))).get("exp")
        return expiry if isinstance(expiry, (int, float)) else None
    except (AttributeError, IndexError, ValueError):
        return None


def item_list(rows, count_key):
    rows = [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []
    counted = [{"name": clean(r.get("name"), 80), "count": r.get(count_key)} for r in rows[:40]]
    return [{**r, "count": r["count"] if type(r["count"]) is int and 0 < r["count"] < 1000 else 1}
            for r in counted if r["name"]]


def route_done(store, here, home):
    """How far along the courier is, 0 at the store and 1 at the door."""
    if not (store and here and home):
        return None
    done, left = metres(store, here), metres(here, home)
    return round(done / (done + left), 3) if done + left else None


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect would carry the Authorization header to another address."""

    def redirect_request(self, *args, **kwargs):
        return None


OPENER = urllib.request.build_opener(NoRedirect)


def request_json(url, headers, form=None, method=None, body=None):
    """A bounded request. Send a `form` or a JSON `body` only to sign in: a
    refusal then means that the session is over."""
    data = urllib.parse.urlencode(form).encode() if form else json.dumps(body).encode() if body else None
    if body:
        headers = {**headers, "Content-Type": "application/json"}
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with OPENER.open(request, timeout=15) as response:
            answer = response.read(MAX_BYTES + 1)
    except urllib.error.HTTPError as error:
        if error.code == 401 or (data and error.code in (400, 403)):
            raise AuthError(f"HTTP {error.code}") from None
        raise (NotFound if error.code == 404 else ServiceError)(f"HTTP {error.code}") from None
    except (OSError, ValueError) as error:
        raise ServiceError(type(error).__name__) from None
    if len(answer) > MAX_BYTES:
        raise ServiceError("response too large")
    try:
        return json.loads(answer)
    except ValueError:
        raise ServiceError("response is not JSON") from None


# ---------------------------------------------------------------- keyring

def load_secret(service):
    try:
        result = subprocess.run(["secret-tool", "lookup", "application", APP, "service", service],
                                capture_output=True, text=True, timeout=30)
        value = json.loads(result.stdout) if result.returncode == 0 else {}
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return {}


def save_secret(service, value):
    try:
        subprocess.run(["secret-tool", "store", "--label", f"Omarchy deliveries: {service}",
                        "application", APP, "service", service],
                       input=json.dumps(value), text=True, check=True, timeout=30,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        raise ServiceError("keyring unavailable") from None


def clear_secret(service):
    subprocess.run(["secret-tool", "clear", "application", APP, "service", service],
                   check=False, timeout=30)


# ---------------------------------------------------------------- browser

class Cancelled(Exception):
    """The sign-in window was closed, or nobody signed in."""


class NoBrowser(Exception):
    """No Chromium-based browser is installed."""


BROWSERS = ("google-chrome-stable", "chromium", "brave", "vivaldi-stable", "microsoft-edge-stable")


def browser_command(profile, *arguments):
    program = next(filter(None, map(shutil.which, BROWSERS)), None)
    if not program:
        raise NoBrowser()
    # Extensions installed for every profile open welcome tabs of their own.
    return [program, f"--user-data-dir={profile}", "--no-first-run", "--no-default-browser-check",
            "--disable-extensions", *arguments]


def stop(process):
    if process.poll() is None:
        os.killpg(process.pid, signal.SIGTERM)
        process.wait(10)


def cookie_saved(provider, profile):
    """When the sign-in cookie was last saved in our own profile, 0 if never.

    Its value is not read. Chrome holds a lock on the file, and writes it about
    every 30 seconds; a half-written one simply counts as not there yet.
    """
    newest = 0
    for path in glob.glob(os.path.join(glob.escape(profile), "**", "Cookies"), recursive=True):
        try:
            store = sqlite3.connect(f"file:{urllib.parse.quote(path)}?immutable=1", uri=True)
            try:
                row = store.execute("SELECT max(last_update_utc) FROM cookies WHERE name = ? AND ltrim(host_key, '.') IN (?, ?)",
                                    (provider.COOKIE, provider.DOMAIN, "www." + provider.DOMAIN)).fetchone()
            finally:
                store.close()
            newest = max(newest, row[0] or 0)
        except sqlite3.Error:
            pass
    return newest


def sign_in_window(provider, profile):
    """An ordinary window that nothing watches or drives. It is closed once the
    sign-in cookie reaches the disk, unless the user closes it first."""
    before = cookie_saved(provider, profile)
    window = subprocess.Popen(browser_command(profile, "--new-window", provider.SIGN_IN), start_new_session=True,
                              stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    deadline = time.monotonic() + SIGN_IN_SECONDS
    try:
        while window.poll() is None and time.monotonic() < deadline and cookie_saved(provider, profile) <= before:
            time.sleep(1)
    finally:
        stop(window)


class Browser:
    """Reads the cookies of our own profile once its window is closed.

    Unseen, on a blank page, so no site is visited unless the service needs its
    STORAGE read. Chrome is spoken to over a private pipe: no debugging port is
    opened, and the everyday profile is not used.
    """

    def __init__(self, profile):
        command = browser_command(profile, "--headless=new", "--remote-debugging-pipe", "about:blank")
        pairs = [os.pipe(), os.pipe()]
        # Clear of 3 and 4, where Chrome expects its two ends.
        theirs_in, self.write = (fcntl.fcntl(fd, fcntl.F_DUPFD_CLOEXEC, 10) for fd in pairs[0])
        self.read, theirs_out = (fcntl.fcntl(fd, fcntl.F_DUPFD_CLOEXEC, 10) for fd in pairs[1])
        for fd in pairs[0] + pairs[1]:
            os.close(fd)

        def place():
            os.dup2(theirs_in, 3)
            os.dup2(theirs_out, 4)

        self.process = subprocess.Popen(
            command,
            preexec_fn=place, pass_fds=(3, 4), start_new_session=True,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        os.close(theirs_in)
        os.close(theirs_out)
        self.buffer, self.serial = b"", 0

    def call(self, method, params=None, session=None, timeout=10):
        self.serial += 1
        try:
            os.write(self.write, json.dumps({"id": self.serial, "method": method, "params": params or {},
                                             **({"sessionId": session} if session else {})}).encode() + b"\0")
            deadline = time.monotonic() + timeout
            while True:
                while b"\0" in self.buffer:
                    message, self.buffer = self.buffer.split(b"\0", 1)
                    message = json.loads(message)
                    if message.get("id") == self.serial:
                        return message.get("result") or {}
                left = deadline - time.monotonic()
                if left <= 0 or not select.select([self.read], [], [], left)[0]:
                    return {}
                chunk = os.read(self.read, 65536)
                if not chunk:
                    raise Cancelled()
                self.buffer += chunk
        except OSError:
            raise Cancelled() from None

    def cookies(self, domain):
        return {c["name"]: c["value"] for c in self.call("Storage.getCookies").get("cookies", [])
                if c.get("domain", "").lstrip(".") in (domain, "www." + domain)}

    def stored(self, page, key):
        """A value the site keeps in local storage, which only a page of that
        site can read: `page` should be a plain one, such as robots.txt."""
        target = self.call("Target.createTarget", {"url": page}).get("targetId")
        session = self.call("Target.attachToTarget", {"targetId": target, "flatten": True}).get("sessionId")
        deadline = time.monotonic() + 15
        origin = "/".join(page.split("/")[:3])
        code = f"location.origin === {json.dumps(origin)} ? localStorage.getItem({json.dumps(key)}) : null"
        while time.monotonic() < deadline:
            value = dig(self.call("Runtime.evaluate", {"expression": code, "returnByValue": True}, session), "result", "value")
            if isinstance(value, str):
                return value
            time.sleep(0.5)
        return ""

    def close(self):
        try:
            self.call("Browser.close", timeout=3)
        except Cancelled:
            pass
        for fd in (self.read, self.write):
            os.close(fd)
        try:
            self.process.wait(5)
        except subprocess.TimeoutExpired:
            stop(self.process)


def sign_in(provider):
    """Let the user sign in, and return a session the service accepts."""
    kept = provider.KEEP_PROFILE
    profile = profile_path(provider) if kept else tempfile.mkdtemp(prefix="sign-in-", dir=RUN_DIR)
    os.makedirs(profile, mode=0o700, exist_ok=True)
    try:
        sign_in_window(provider, profile)
        browser = Browser(profile)
        try:
            found = browser.stored(*provider.STORAGE) if provider.STORAGE else browser.cookies(provider.DOMAIN).get(provider.COOKIE)
            token = session_value(found)
        finally:
            browser.close()
        if not token or not provider.usable(token):
            raise AuthError("not signed in")
        return token
    finally:
        if not kept:
            shutil.rmtree(profile, ignore_errors=True)


def profile_path(provider):
    return os.path.join(STATE_DIR, "deliveries-browser", provider.DOMAIN)


# ---------------------------------------------------------------- services

class Orders:
    """Food orders behind a sign-in.

    The user signs in at SIGN_IN; COOKIE appearing for DOMAIN tells that it is
    done. The session is that cookie, or the STORAGE entry (page, key). A
    service gives poll() and connect(). poll() returns only the fields of
    blank() it knows. The stages, in order, are received, accepted, preparing,
    ready, delivering, delivered and cancelled; anything else is unknown.
    """
    # Keep the window's profile only if a later sign-in is easier with it.
    KEEP_PROFILE = False
    STORAGE = None
    # The session ends by itself soon after each sign-in: the bar then only
    # asks for a new one while an order is under way.
    SHORT_SESSION = False

    def __init__(self):
        self.secret = load_secret(self.ID)

    def save(self, secret):
        self.secret = secret
        save_secret(self.ID, secret)

    @staticmethod
    def usable(_token):
        return True     # when trying it would use it up; connect() does that once

    @classmethod
    def blank(cls, _order):
        return {
            "service": cls.ID, "serviceName": cls.name, "id": "", "title": cls.name, "stage": "unknown", "note": "",
            "etaMs": None, "etaMinMs": None, "etaMaxMs": None, "distance": None, "route": None, "courier": "",
            "itemList": [], "items": 0, "orderNumber": ""}


def clock_window(text, now):
    """"16:05 - 16:25" as two times in milliseconds, on the day nearest to now."""
    times = re.findall(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", text) if isinstance(text, str) else []
    if len(times) != 2:
        return None
    today, ends = datetime.fromtimestamp(now), []
    for hour, minute in times:
        at = today.replace(hour=int(hour), minute=int(minute), second=0, microsecond=0)
        at = min((at + timedelta(days=d) for d in (-1, 0, 1)), key=lambda t: abs(t.timestamp() - now))
        ends.append(int(at.timestamp() * 1000))
    return tuple(ends) if ends[0] <= ends[1] else None


def day(value):
    """The date at the start of a value, or nothing."""
    match = re.match(r"\d{4}-\d\d-\d\d(?!\d)", value) if isinstance(value, str) else None
    return match[0] if match else ""


def local_day(value):
    """The date here at a moment: milliseconds, or an ISO time with its offset."""
    moment = epoch_ms(value)
    return time.strftime("%Y-%m-%d", time.localtime(moment / 1000)) if moment else ""


def language():
    """The language picked in Omarchy, such as "fr" or "pt"."""
    try:
        with open(os.environ.get("OMARCHY_LANGUAGE_FILE") or LANGUAGE) as file:
            return re.split(r"[-_.\s]", file.read(20).strip() + " ")[0].lower() or "en"
    except (OSError, ValueError):
        return "en"


class Parcels:
    """Parcels followed by number through a carrier's public tracking service.

    No account: the number is all it takes. A service gives NUMBER, PAGE,
    look_up() and parse(), which returns only the fields of blank() it knows.
    The stages are registered, transit, out, pickup, delivered, returned and
    attention; anything else is unknown.
    """
    EVERY = 1800
    MAX = 10
    HEADERS = {"Accept": "application/json", "User-Agent": AGENT}
    # Other ways to write the number: spaced out, or so plain that it only
    # counts when it is all that was copied. `number()` puts them right.
    WRITTEN = ALONE = None

    def __init__(self):
        saved = read_json(PARCELS).get(self.ID)
        self.parcels = [p for p in saved if isinstance(p, dict) and re.fullmatch(self.NUMBER, str(p.get("id")))
                        ][:self.MAX] if isinstance(saved, list) else []
        # Kept on disk: a parcel's step can change while the computer is off.
        self.before = {p["id"]: {"stage": p["stage"]} for p in self.parcels if p.get("stage")}

    @classmethod
    def number(cls, written):
        return re.sub(r"\s", "", written)

    def save(self):
        write_json(PARCELS, {**read_json(PARCELS), self.ID: self.parcels})

    def poll(self, _followed):
        found, kept = [], []
        yesterday = time.strftime("%Y-%m-%d", time.localtime(time.time() - 86400))
        for parcel in self.parcels:
            was = parcel.get("stage")
            try:
                item = {**self.blank(parcel), **self.parse(self.look_up(parcel["id"]))}
            except NotFound:       # carriers forget a parcel some time after its delivery
                if was in ENDED:
                    continue
                item = self.blank(parcel)
            item["title"] = clean(parcel.get("name"), 40) or item["title"]
            # Told already, and a day has passed: off the list.
            if item["stage"] in ENDED and was == item["stage"] and item["changed"] < yesterday:
                continue
            found.append(item)
            kept.append({**parcel, "stage": item["stage"] if item["stage"] != "unknown" else was})
        if kept != self.parcels:
            self.parcels = kept
            self.save()
        return found

    @classmethod
    def blank(cls, parcel):
        return {
            "service": cls.ID, "serviceName": cls.name, "kind": "parcel", "id": parcel["id"], "title": "",
            "stage": "unknown", "note": "", "changed": "", "etaMs": None, "etaMinMs": None, "etaMaxMs": None,
            "distance": None, "route": None, "orderNumber": parcel["id"], "items": 0, "itemList": [], "courier": "",
            "history": [], "place": "", "until": "", "expected": {}, "grams": 0, "url": cls.PAGE + parcel["id"]}

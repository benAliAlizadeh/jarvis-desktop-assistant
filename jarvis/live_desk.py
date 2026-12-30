"""Open public city cameras together in the user's browser."""
import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from time import monotonic
from uuid import uuid4


# Each camera keeps a publisher link alongside its embeddable player.
CAMERAS = {
    "istanbul": ("استانبول", "Istanbul", "Sarıyer Live",
                 "https://sariyer.live/en/live/sariyer-entrance", "https://sariyer.live/en/live/sariyer-entrance",
                 (41.16, 29.05), "Europe/Istanbul"),
    "helsinki": ("هلسینکی", "Helsinki", "Port of Helsinki",
                 "CvOB-Is_yYU", "https://finland.fi/facts-stats-and-info/webcam/", (60.17, 24.95), "Europe/Helsinki"),
    "tokyo": ("توکیو", "Tokyo", "HMTV · Tokyo Bay",
              "https://player.kick.com/hmtv-live?autoplay=true&muted=true", "https://kick.com/hmtv-live",
              (35.65, 139.80), "Asia/Tokyo"),
    "krakow": ("کراکوف", "Kraków", "HORN · Bagry Marina",
               "https://horncam.mkilinski.dev/", "https://horncam.mkilinski.dev/", (50.02, 19.99), "Europe/Warsaw"),
}

# Windy's public, keyless player shows a dated sequence from another camera in the same city.
TIMELAPSES = {"istanbul": "1361788337", "tokyo": "1349760603", "helsinki": "1508248462"}


def camera_request(text):
    text = text.strip(" .!")
    if text in ("open live cameras", "show live cameras", "live cameras", "open world desk", "show world map",
                "اتاق جهان رو باز کن", "نقشه جهان رو نشون بده", "دوربین های زنده", "پخش زنده شهرها", "پخش زنده شهرها رو باز کن"):
        return "desk"
    if text in ("close live cameras", "close all cameras", "دوربین ها رو ببند", "پخش زنده رو ببند"):
        return "close"
    aliases = {name: city for city, (fa, *_) in CAMERAS.items() for name in (fa, city)}
    aliases.update({"kraków": "krakow", "کراکو": "krakow"})
    city = "(?:" + "|".join(aliases) + ")"
    group = rf"({city}(?: (?:and|و) {city}){{0,{len(CAMERAS)-1}}})"
    english = r"(?:(?:open|show|watch|add) (?:me )?(?:the |a )?)?"
    camera = r"(?:live (?:cameras?|cams?|streams?)|webcams?)"
    persian = r"(?:یه |یک )?(?:دوربین(?: ?های)?(?: زنده)?|لایو|پخش زنده)(?: ی)? (?:از |شهر )?"
    for pattern in (english + camera + r" (?:in |of |from )?" + group,
                    english + group + r" (?:" + camera + r"|live)",
                    persian + group + r"(?:(?: رو| را)?(?: هم)? (?:باز کن|نشون بده|نشان بده|پخش کن|اضافه کن|بیار))?"):
        match = re.fullmatch(pattern, text)
        if match:
            return ",".join(dict.fromkeys(aliases[s] for s in re.split(" (?:and|و) ", match[1])))
    return ""


class LiveDesk:
    def __init__(self, language):
        self.language = language
        self.lock = threading.Lock()
        self.requests = {}
        self.viewers = {}
        self.opened = None
        self.revision = 0
        self.path = "/" + uuid4().hex + "/"
        assets = {
            route: (Path(__file__).with_name(filename).read_bytes(), mime)
            for route, filename, mime in (
                ("", "live_desk.html", "text/html; charset=utf-8"),
                ("city_globe.js", "city_globe.js", "text/javascript; charset=utf-8"),
                ("land", "globe_land.json", "application/json"),
            )
        }
        # The optional webcam controller runs on a separate loopback origin.
        gesture_html = Path(__file__).with_name("desk_gestures.html").read_bytes()
        desk = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_GET(self):
                host = self.headers.get("Host")
                if not self.path.startswith(desk.path) or host not in (desk.address, desk.gesture_host):
                    self.send_error(404)
                    return
                route = self.path[len(desk.path):]
                viewer = re.fullmatch(r"(state|leave)/([a-zA-Z0-9-]{1,48})", route)
                if host == desk.gesture_host:
                    if route != "movement":
                        self.send_error(404)
                        return
                    body, mime = gesture_html, "text/html; charset=utf-8"
                elif route in assets:
                    body, mime = assets[route]
                elif viewer:
                    kind, tab = viewer.groups()
                    with desk.lock:
                        if kind == "leave":
                            desk.viewers.pop(tab, None)
                            if not desk.viewers:
                                desk.opened = None
                        else:
                            desk.viewers[tab] = monotonic()
                        state = dict(language=desk.language, places=CAMERAS, timelapses=TIMELAPSES,
                                     requested=desk.requests.copy())
                    body, mime = json.dumps(state).encode(), "application/json"
                else:
                    self.send_error(404)
                    return
                self.send_response(200)
                self.send_header("Content-Type", mime)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
                self.send_header("X-Frame-Options", "DENY")
                self.send_header("Permissions-Policy", "microphone=(), camera=" + ("(self)" if host == desk.gesture_host else "()"))
                if host == desk.gesture_host:
                    self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; media-src blob:; frame-ancestors 'none'; form-action 'none'; base-uri 'none'")
                self.end_headers()
                try:
                    self.wfile.write(body)
                except (BrokenPipeError, ConnectionResetError):
                    pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.address = "127.0.0.1:" + str(self.server.server_port)
        self.gesture_host = "localhost:" + str(self.server.server_port)
        self.url = "http://" + self.address + self.path
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
        self.thread.start()

    def show(self, place, open_browser):
        now = monotonic()
        with self.lock:
            self.viewers = {k: t for k, t in self.viewers.items() if now - t < 65}
            if place == "desk" and not self.requests:
                place = "krakow"
            for city in place.split(","):
                if city not in CAMERAS:
                    continue
                self.revision += 1
                self.requests[city] = self.revision
            launch = not self.viewers and (self.opened is None or now - self.opened > 4)
            if launch:
                self.opened = now
        if launch:
            try:
                open_browser(self.url)
            except OSError:
                with self.lock:
                    self.opened = None
                raise

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

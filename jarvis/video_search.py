"""YouTube video destinations and the official public catalogue request."""
import json
import re
from urllib.parse import parse_qs, urlencode, urlsplit

VIDEO_ID = re.compile(r"[\w-]{11}", re.ASCII)


def watch_url(ident):
    if isinstance(ident, str) and VIDEO_ID.fullmatch(ident):
        return "https://www.youtube.com/watch?" + urlencode({"v": ident, "autoplay": 1})
    return ""


def saved_video(url):
    try:
        parts = urlsplit(url)
        if parts.scheme != "https" or parts.username or parts.password or parts.port:
            return ""
        if parts.hostname in ("www.youtube.com", "youtube.com", "music.youtube.com", "m.youtube.com") and parts.path == "/watch":
            return watch_url(parse_qs(parts.query).get("v", [""])[0])
        if parts.hostname == "youtu.be":
            return watch_url(parts.path[1:])
    except ValueError:
        pass
    return ""


def video_request(title, secret):
    from PySide6.QtCore import QUrl
    from PySide6.QtNetwork import QNetworkRequest
    query = urlencode(dict(part="snippet", type="video", q=title, maxResults=1, fields="items(id/videoId)"))
    req = QNetworkRequest(QUrl.fromEncoded(("https://youtube.googleapis.com/youtube/v3/search?" + query).encode("ascii")))
    req.setRawHeader(b"X-Goog-Api-Key", secret.encode("ascii"))
    req.setAttribute(QNetworkRequest.RedirectPolicyAttribute, QNetworkRequest.ManualRedirectPolicy)
    req.setTransferTimeout(8000)
    return req


def first_video(data):
    if len(data) > 8192:
        return ""
    try:
        return watch_url(json.loads(data)["items"][0]["id"]["videoId"])
    except (ValueError, LookupError, TypeError, UnicodeError):
        return ""

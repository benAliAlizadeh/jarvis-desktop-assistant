"""One optional job per process. Inputs and results travel through pipes."""
import http.client
import ipaddress
import json
import os
import re
import sys
from pathlib import Path

from .vision import ASSETS, DATA, LANGUAGES, MAX_PHOTO, MAX_PIXELS, MAX_TEXT, public_url


def recognize(options, source):
    from tools.downloads import valid
    lang = options["language"]
    code = options.get("code", False)
    if type(code) is not bool or (code and lang != "eng"):
        raise ValueError
    w, h, stride = options["width"], options["height"], options["stride"]
    if (lang not in LANGUAGES or not all(type(v) is int for v in (w, h, stride))
            or min(w, h) < 8 or w * h > MAX_PIXELS or not w <= stride < w + 4):
        raise ValueError
    pixels = source.read(stride*h + 1)
    if len(pixels) != stride*h:
        raise ValueError
    for name in lang.split("+"):
        if not valid(DATA / (name + ".traineddata"), ASSETS[name]):
            raise FileNotFoundError
    import tesserocr

    def run(languages):
        layout = tesserocr.PSM.SINGLE_BLOCK if code else tesserocr.PSM.AUTO
        with tesserocr.PyTessBaseAPI(path=str(DATA), lang=languages, psm=layout) as engine:
            if code:
                engine.SetVariable("preserve_interword_spaces", "1")
            engine.SetImageBytes(pixels, w, h, 1, stride)
            engine.SetSourceResolution(200)
            text = engine.GetUTF8Text().strip()
            if not text:
                engine.SetPageSegMode(tesserocr.PSM.AUTO if code else tesserocr.PSM.SINGLE_BLOCK)
                engine.SetImageBytes(pixels, w, h, 1, stride)
                engine.SetSourceResolution(200)
                text = engine.GetUTF8Text().strip()
            return text, engine.MeanTextConf()

    text, confidence = run(lang)
    # Mixed recognition can split a Persian word into Latin fragments. Compare language
    # priorities only on uncertain, predominantly Persian passages.
    if lang == "eng+fas" and confidence < 85 and len(re.findall("[آ-ی]", text)) > len(re.findall("[a-zA-Z]", text)):
        alternate, score = run("fas+eng")
        if alternate and score > confidence:
            text = alternate
    return text[:MAX_TEXT].encode("utf-8")


def photo(index):
    if type(index) is not int or index not in range(4):
        raise ValueError
    import cv2
    cap = cv2.VideoCapture(index)
    try:
        if not cap.isOpened():
            raise OSError
        frame = None
        for _ in range(5):
            ok, current = cap.read()
            if ok:
                frame = current
        if frame is None:
            raise OSError
        ok, buf = cv2.imencode(".png", frame)
        if not ok or len(buf) > MAX_PHOTO:
            raise ValueError
        return buf.tobytes()
    finally:
        cap.release()


def fetch_page(url):
    parts = public_url(url)
    conn = http.client.HTTPSConnection(parts.hostname, timeout=10)
    try:
        conn.connect()
        ip = ipaddress.ip_address(conn.sock.getpeername()[0])
        if not ip.is_global or ip.is_multicast:
            raise ValueError
        dest = (parts.path or "/") + ("?" + parts.query if parts.query else "")
        conn.request("GET", dest, headers={"Accept": "text/html", "Accept-Encoding": "identity"})
        reply = conn.getresponse()
        if (reply.status != 200 or reply.headers.get_content_type() != "text/html"
                or reply.headers.get("Content-Encoding", "identity").lower() != "identity"):
            raise ValueError
        raw = reply.read(1048577)
        if len(raw) > 1048576:
            raise ValueError
        return raw.decode("utf-8-sig")
    finally:
        conn.close()


def render_html(browser, html):
    # No browser account, subresources, redirects, page scripts or live form interactions.
    context = browser.new_context(offline=True, java_script_enabled=False, service_workers="block",
                                  accept_downloads=False)
    try:
        context.route("**/*", lambda route: route.abort())
        page = context.new_page()
        page.set_default_timeout(5000)
        page.set_content(html, wait_until="domcontentloaded")
        return page.locator("body").inner_text().strip()[:MAX_TEXT]
    finally:
        context.close()


def web_text(url):
    from playwright.sync_api import sync_playwright
    public_url(url)
    browser_path = None
    for variable in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        base = Path(os.environ.get(variable, ""))
        if not base.is_absolute():
            continue
        for relative in ("Microsoft/Edge/Application/msedge.exe", "Google/Chrome/Application/chrome.exe"):
            if (base / relative).is_file():
                browser_path = base / relative
                break
        if browser_path:
            break
    if not browser_path:
        raise FileNotFoundError
    html = fetch_page(url)
    with sync_playwright() as driver:
        browser = driver.chromium.launch(executable_path=str(browser_path), headless=True,
                                         chromium_sandbox=True, timeout=10000)
        try:
            return render_html(browser, html).encode("utf-8")
        finally:
            browser.close()


def main(source, output):
    options = json.loads(source.readline(4096).decode("utf-8"))
    mode = options["job"]
    if mode == "ocr":
        data = recognize(options, source)
    elif mode == "photo":
        data = photo(options["device"])
    elif mode == "web":
        data = web_text(options["url"])
    else:
        raise ValueError
    output.write(data)


if __name__ == "__main__":
    try:
        main(sys.stdin.buffer, sys.stdout.buffer)
    except (ImportError, FileNotFoundError):
        sys.exit(2)
    except Exception:
        # Never send raw library errors, screen text, file paths or URLs to logs.
        sys.exit(1)

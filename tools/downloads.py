"""Verified, resumable downloads for optional setup tools. Standard library only."""
import hashlib
import http.client
import re
import ssl
import time
import urllib.error
import urllib.request
from contextlib import contextmanager

READ = 64 * 1024
WINDOW = 8 * 1024 * 1024
RETRIES = 6
RESUME_LIMIT = 30
TIMEOUT = 120
HEADERS = {"User-Agent": "JarvisDesktop-Setup/0.4.3", "Accept-Encoding": "identity"}


class TransferError(OSError):
    """Remote transfer failed. Never retry local disk errors as network faults."""


class InterruptedTransfer(TransferError):
    """Only a temporary network interruption qualifies for extended retries."""


def valid(path, spec):
    if not path.is_file() or path.stat().st_size != spec["bytes"]:
        return False
    with path.open("rb") as stream:
        digest = hashlib.sha256()
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
        return digest.hexdigest() == spec["sha256"]


def length(path):
    return path.stat().st_size if path.is_file() else 0


def network(operation):
    try:
        return operation()
    except urllib.error.HTTPError as exc:
        exc.close()
        if exc.code in (408, 500, 502, 503, 504):
            raise InterruptedTransfer(f"HTTP {exc.code}") from exc
        raise TransferError(f"HTTP {exc.code}") from exc
    except (OSError, http.client.HTTPException) as exc:
        cause = getattr(exc, "reason", exc)
        if isinstance(cause, ssl.SSLCertVerificationError):
            raise RuntimeError("TLS certificate check failed. Check the system clock and network.") from exc
        transient = (TimeoutError, ConnectionError, ssl.SSLEOFError, http.client.IncompleteRead)
        error = InterruptedTransfer if isinstance(cause, transient) else TransferError
        raise error(f"{type(cause).__name__}: {str(cause)[:120]}") from exc


@contextmanager
def response(url, start, end, total):
    if not url.startswith("https://"):
        raise ValueError("HTTPS required")
    req = urllib.request.Request(url, headers=HEADERS)
    if end + 1 < total:
        req.add_header("Range", f"bytes={start}-{end}")
    elif start:
        req.add_header("Range", f"bytes={start}-")
    with network(lambda: urllib.request.urlopen(req, timeout=TIMEOUT)) as stream:
        if hasattr(stream, "geturl") and not stream.geturl().startswith("https://"):
            raise TransferError("Unsafe redirect")
        headers = getattr(stream, "headers", {})
        if headers.get("Content-Encoding", "identity").lower() != "identity":
            raise TransferError("Unexpected transfer encoding")
        if stream.status == 206:
            value = headers.get("Content-Range", "")
            match = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", value, re.I)
            if not match:
                raise TransferError("Missing or invalid Content-Range")
            first, last, size = map(int, match.groups())
            if first != start or size != total or not first <= last <= end:
                raise TransferError("Unexpected download range or file version")
        elif stream.status == 200 and start == 0:
            last = total - 1
        else:
            raise TransferError("Resume not supported by this response. Partial file kept.")
        amount = last - start + 1
        if headers.get("Content-Length") not in (None, str(amount)):
            raise TransferError("Incorrect response length")
        yield stream, amount


def transfer(url, partial, total, start, progress):
    end = min(total, start + WINDOW) - 1
    with response(url, start, end, total) as (stream, remaining):
        read = getattr(stream, "read1", stream.read)
        with partial.open("ab") as out:
            if out.tell() != start:
                raise RuntimeError("Partial file changed. Run only one setup at a time.")
            while remaining:
                block = network(lambda: read(min(READ, remaining)))
                if not block:
                    raise InterruptedTransfer("Connection closed before the requested range completed")
                if len(block) > remaining:
                    raise TransferError("Response exceeded the requested range")
                out.write(block)
                remaining -= len(block)
                progress(out.tell())


def download(dest, spec, urls, title, *, resume_only=False):
    """Keep the old .part format. Promote only a complete file with the expected hash."""
    if valid(dest, spec):
        print("Verified", title)
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    partial = dest.with_name(dest.name + ".part")
    size = spec["bytes"]
    offset = length(partial)
    if resume_only and not 0 < offset <= size:
        raise RuntimeError(f"No usable download to resume at {partial}. No new download started.")
    baseline = offset
    failures = source = 0
    started = time.monotonic()
    last = -1.0

    def show(n):
        nonlocal last
        now = time.monotonic()
        if now - last >= 1 or n == size:
            speed = (n - baseline) / max(0.01, now - started) / 1024
            print(f"\r{title}  {n/size:6.2%}   {n/1e6:.2f}/{size/1e6:.2f} MB  {speed:.0f} KiB/s   ",
                  end="", flush=True)
            last = now

    if offset:
        print(f"Found {offset:,} bytes for {title}. Checking or resuming.")
    while offset < size:
        before = offset
        try:
            transfer(urls[source], partial, size, offset, show)
            failures = 0
        except TransferError as exc:
            offset = length(partial)
            if resume_only and offset < before:
                raise RuntimeError("Partial file shrank or disappeared. Stop other downloads.") from exc
            if offset > before:
                failures = 0
            failures += 1
            print(f"\n{title} interrupted at {offset:,} bytes. {exc}")
            extended = resume_only and isinstance(exc, InterruptedTransfer)
            limit = RESUME_LIMIT if extended else RETRIES
            if failures >= limit:
                raise OSError(f"Retry limit reached. Re-run setup to resume {partial}") from exc
            source = (source + 1) % len(urls)
            delay = min(60 if extended else 16, 2 ** (failures - 1))
            print(f"Retry in {delay}s ({failures}/{limit}). Ctrl+C to pause.")
            time.sleep(delay)
        else:
            offset = length(partial)
            if offset <= before:
                raise RuntimeError("Partial file did not grow. Stop other downloads.")
    if not valid(partial, spec):
        # A full but invalid partial must never become a model or an installer.
        partial.unlink(missing_ok=True)
        raise OSError(f"Size or SHA-256 mismatch for {title}. Re-run to download a fresh copy.")
    partial.replace(dest)
    print(" verified")

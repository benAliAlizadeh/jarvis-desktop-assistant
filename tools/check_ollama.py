"""Check only local model names. No prompts, downloads, proxies or redirects."""
import http.client
import json

if not __package__:
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from jarvis.chat import DEFAULT_MODEL, inventory

CANDIDATES = (DEFAULT_MODEL, "qwen3:4b", "qwen3:1.7b")


def available():
    conn = http.client.HTTPConnection("127.0.0.1", 11434, timeout=3)
    try:
        conn.request("GET", "/api/tags")
        reply = conn.getresponse()
        if reply.status != 200:
            raise ValueError("Unexpected local server response.")
        data = json.loads(reply.read(1024 * 1024))
        return set(inventory(data))
    finally:
        conn.close()


def main():
    try:
        models = available()
    except (http.client.HTTPException, OSError, ValueError) as exc:
        print("Local Ollama not available. Start Ollama and try again.", exc)
        return 1
    print("Local service responded on 127.0.0.1:11434.")
    for model in CANDIDATES:
        print(model, "listed" if model in models else "not listed")
    if models.isdisjoint(CANDIDATES):
        print("Optional download: ollama pull qwen3:4b-instruct")
        return 2
    print("Model listed. This check did not load a model or test inference.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

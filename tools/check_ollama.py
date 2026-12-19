"""Check only local model names. No prompts, downloads, proxies or redirects."""
import http.client
import json

CANDIDATES = ("qwen3:4b", "qwen3:1.7b")


def available():
    conn = http.client.HTTPConnection("127.0.0.1", 11434, timeout=3)
    try:
        conn.request("GET", "/api/tags")
        reply = conn.getresponse()
        if reply.status != 200:
            raise ValueError("Unexpected local server response.")
        data = json.loads(reply.read(1024 * 1024))
        if not isinstance(data, dict) or not isinstance(data.get("models"), list):
            raise ValueError("Invalid model list.")
        return {item.get("name") for item in data["models"] if isinstance(item, dict)
                and isinstance(item.get("name"), str) and not item.get("remote_host")}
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
        print("Optional download: ollama pull qwen3:4b")
        return 2
    print("Model listed. This check did not load a model or test inference.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""One language per application session. Command input is always bilingual."""
_code = "en"


def select(code):
    global _code
    if code not in ("en", "fa"):
        raise ValueError("Unsupported language")
    _code = code


def current():
    return _code


def tr(en, fa):
    return fa if _code == "fa" else en

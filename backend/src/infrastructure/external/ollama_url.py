import os
from urllib.parse import urlparse

DEFAULT_OLLAMA_ALLOWED_URLS: tuple[str, ...] = (
    "http://host.docker.internal:11434",
    "http://localhost:11434",
    "http://127.0.0.1:11434",
)
_ALLOWED_SCHEMES: frozenset[str] = frozenset({"http", "https"})
_DEFAULT_PORTS: dict[str, int] = {"http": 80, "https": 443}
_FORBIDDEN_CHARS: frozenset[str] = frozenset({"?", "#", ";", "@", "\\"})


def _canonicalize_ollama_url(raw_url: str) -> str:
    if not isinstance(raw_url, str) or not raw_url:
        raise ValueError("Ollama URL must be a non-empty string")

    if any(ord(ch) <= 0x20 or ord(ch) == 0x7F or ch in _FORBIDDEN_CHARS for ch in raw_url):
        raise ValueError("Ollama URL contains forbidden characters")

    parsed = urlparse(raw_url)
    scheme = parsed.scheme.lower()
    if scheme not in _ALLOWED_SCHEMES:
        raise ValueError("Ollama URL scheme must be http or https")

    if parsed.username is not None or parsed.password is not None:
        raise ValueError("Ollama URL must not contain credentials")

    if parsed.path not in ("", "/") or parsed.params or parsed.query or parsed.fragment:
        raise ValueError("Ollama URL must not contain a path, query, or fragment")

    hostname = parsed.hostname
    if not hostname:
        raise ValueError("Ollama URL must include a hostname")
    hostname = hostname.lower()

    try:
        explicit_port = parsed.port
    except ValueError as exc:
        raise ValueError("Ollama URL contains an invalid port") from exc

    port = explicit_port if explicit_port is not None else _DEFAULT_PORTS[scheme]
    if not (1 <= port <= 65535):
        raise ValueError("Ollama URL port is out of valid range")

    host_part = f"[{hostname}]" if ":" in hostname else hostname
    expected_netloc = f"{host_part}:{explicit_port}" if explicit_port is not None else host_part
    if parsed.netloc.lower() != expected_netloc:
        raise ValueError("Ollama URL contains a malformed host or port")

    return f"{scheme}://{host_part}:{port}"


def get_allowed_ollama_urls() -> tuple[str, ...]:
    raw_env = os.environ.get("OLLAMA_ALLOWED_URLS", "").strip()
    if not raw_env:
        return DEFAULT_OLLAMA_ALLOWED_URLS

    allowed: list[str] = []
    for entry in raw_env.split(","):
        candidate = entry.strip()
        if not candidate:
            continue
        canonical = _canonicalize_ollama_url(candidate)
        if canonical not in allowed:
            allowed.append(canonical)

    if not allowed:
        raise ValueError("OLLAMA_ALLOWED_URLS must contain at least one valid URL")
    return tuple(allowed)


def get_default_ollama_base_url() -> str:
    return get_allowed_ollama_urls()[0]


def validate_ollama_base_url(raw_url: str) -> str:
    canonical = _canonicalize_ollama_url(raw_url)
    for allowed_url in get_allowed_ollama_urls():
        if canonical == allowed_url:
            return allowed_url
    raise ValueError("Ollama URL is not in the server allowlist")

import pytest
from infrastructure.external.ollama_url import (
    DEFAULT_OLLAMA_ALLOWED_URLS,
    get_allowed_ollama_urls,
    get_default_ollama_base_url,
    validate_ollama_base_url,
)


def test_default_allowed_urls(monkeypatch):
    monkeypatch.delenv("OLLAMA_ALLOWED_URLS", raising=False)
    assert get_allowed_ollama_urls() == DEFAULT_OLLAMA_ALLOWED_URLS
    assert get_default_ollama_base_url() == "http://host.docker.internal:11434"


@pytest.mark.parametrize(
    "raw_url,expected",
    [
        ("http://host.docker.internal:11434", "http://host.docker.internal:11434"),
        ("http://localhost:11434", "http://localhost:11434"),
        ("http://127.0.0.1:11434", "http://127.0.0.1:11434"),
        ("http://localhost:11434/", "http://localhost:11434"),
        ("HTTP://LOCALHOST:11434", "http://localhost:11434"),
    ],
)
def test_validate_accepts_default_allowlisted_urls(monkeypatch, raw_url, expected):
    monkeypatch.delenv("OLLAMA_ALLOWED_URLS", raising=False)
    assert validate_ollama_base_url(raw_url) == expected


@pytest.mark.parametrize(
    "bad_url",
    [
        "",
        "   ",
        "http://169.254.169.254",
        "http://169.254.169.254/latest/meta-data/",
        "http://host.docker.internal:8000",
        "http://localhost:22",
        "http://127.0.0.1:6379",
        "http://backend:8000",
        "http://localhost:11434?foo=bar",
        "http://localhost:11434?",
        "http://localhost:11434#fragment",
        "http://localhost:11434#",
        "http://localhost:11434;param",
        "http://localhost:11434/api/other",
        "http://localhost:11434/../secret",
        "http://localhost:11434@169.254.169.254",
        "http://user:pass@localhost:11434",
        "http://localhost:11434\\@evil.com",
        "file:///etc/passwd",
        "gopher://127.0.0.1:11434",
        "ftp://localhost:11434",
        "http://localhost:11434\r\nX-Injected: 1",
        " http://localhost:11434 ",
        "http://localhost:011434",
        "http://localhost:",
        "http://localhost:99999",
        "http://2130706433:11434",
        "http://0x7f000001:11434",
    ],
)
def test_validate_rejects_disallowed_or_malformed_urls(monkeypatch, bad_url):
    monkeypatch.delenv("OLLAMA_ALLOWED_URLS", raising=False)
    with pytest.raises(ValueError):
        validate_ollama_base_url(bad_url)


def test_custom_allowed_urls_from_env(monkeypatch):
    monkeypatch.setenv(
        "OLLAMA_ALLOWED_URLS",
        "https://ollama.internal, http://[::1]:11434/",
    )
    assert get_allowed_ollama_urls() == (
        "https://ollama.internal:443",
        "http://[::1]:11434",
    )
    assert validate_ollama_base_url("https://ollama.internal") == "https://ollama.internal:443"
    assert validate_ollama_base_url("https://ollama.internal:443") == "https://ollama.internal:443"
    assert validate_ollama_base_url("http://[::1]:11434") == "http://[::1]:11434"

    with pytest.raises(ValueError):
        validate_ollama_base_url("http://localhost:11434")


def test_invalid_env_allowlist_fails_closed(monkeypatch):
    monkeypatch.setenv("OLLAMA_ALLOWED_URLS", "http://localhost:11434?bad=1")
    with pytest.raises(ValueError):
        get_allowed_ollama_urls()

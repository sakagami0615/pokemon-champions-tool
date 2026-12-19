import os
import stat
from domain.entities.llm_config import LLMConfig, ProviderSettings
from infrastructure.persistence.api_key_resolver import resolve_api_key
from infrastructure.persistence.json_llm_config_repository import JsonLLMConfigRepository


def test_get_config_returns_default_when_no_file(tmp_path):
    repo = JsonLLMConfigRepository(data_dir=tmp_path)
    config = repo.get_config()
    assert config.selected_provider == "openai"
    assert config.providers["anthropic"].model == "claude-sonnet-4-6"
    assert config.providers["openai"].model == "gpt-4o"
    assert config.providers["google"].model == "gemini-2.0-flash"
    assert config.providers["ollama"].model is None
    assert config.providers["ollama"].base_url == "http://host.docker.internal:11434"


def test_save_and_get_config_roundtrip(tmp_path):
    repo = JsonLLMConfigRepository(data_dir=tmp_path)
    config = LLMConfig(
        selected_provider="openai",
        providers={
            "anthropic": ProviderSettings(model="claude-sonnet-4-6", base_url=None),
            "openai": ProviderSettings(model="gpt-4o-mini", base_url=None),
            "google": ProviderSettings(model="gemini-2.0-flash", base_url=None),
            "ollama": ProviderSettings(model=None, base_url="http://host.docker.internal:11434"),
        },
    )
    repo.save_config(config)
    loaded = repo.get_config()
    assert loaded.selected_provider == "openai"
    assert loaded.providers["openai"].model == "gpt-4o-mini"
    assert loaded.providers["ollama"].base_url == "http://host.docker.internal:11434"


def test_save_creates_json_file_with_0600_permissions(tmp_path):
    repo = JsonLLMConfigRepository(data_dir=tmp_path)
    config = LLMConfig(
        selected_provider="anthropic",
        providers={"anthropic": ProviderSettings(model="claude-sonnet-4-6", base_url=None)},
    )
    repo.save_config(config)
    config_file = tmp_path / "llm_config.json"
    assert config_file.exists()
    mode = stat.S_IMODE(os.stat(config_file).st_mode)
    assert mode == 0o600


def test_save_tightens_existing_0644_file_to_0600(tmp_path):
    config_file = tmp_path / "llm_config.json"
    config_file.write_text("{}", encoding="utf-8")
    os.chmod(config_file, 0o644)

    repo = JsonLLMConfigRepository(data_dir=tmp_path)
    config = LLMConfig(
        selected_provider="openai",
        providers={"openai": ProviderSettings(model="gpt-4o", base_url=None)},
    )
    repo.save_config(config)
    mode = stat.S_IMODE(os.stat(config_file).st_mode)
    assert mode == 0o600


def test_get_config_creates_data_dir_if_missing(tmp_path):
    nested = tmp_path / "nested" / "dir"
    repo = JsonLLMConfigRepository(data_dir=nested)
    config = repo.get_config()
    assert config.selected_provider == "openai"


def test_resolve_api_key_prefers_env_over_config(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-from-env")
    key, source = resolve_api_key("openai", "sk-from-config")
    assert key == "sk-from-env"
    assert source == "env"


def test_resolve_api_key_falls_back_to_config(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    key, source = resolve_api_key("openai", "sk-from-config")
    assert key == "sk-from-config"
    assert source == "config"


def test_resolve_api_key_google_supports_gemini_and_google_env(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("GOOGLE_API_KEY", "google-env-key")
    key, source = resolve_api_key("google", None)
    assert key == "google-env-key"
    assert source == "env"

    monkeypatch.setenv("GEMINI_API_KEY", "gemini-env-key")
    key, source = resolve_api_key("google", None)
    assert key == "gemini-env-key"
    assert source == "env"


def test_resolve_api_key_returns_none_when_unset(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    key, source = resolve_api_key("anthropic", None)
    assert key is None
    assert source is None

import dataclasses
import json
import os
from pathlib import Path
from domain.entities.llm_config import LLMConfig, ProviderSettings
from domain.repositories.llm_config_repository import ILLMConfigRepository

_DEFAULT_CONFIG: dict = {
    "selected_provider": "openai",
    "providers": {
        "anthropic": {"model": "claude-sonnet-4-6", "base_url": None, "api_key": None},
        "openai": {"model": "gpt-4o", "base_url": None, "api_key": None},
        "google": {"model": "gemini-2.0-flash", "base_url": None, "api_key": None},
        "ollama": {"model": None, "base_url": "http://host.docker.internal:11434", "api_key": None},
    },
}


class JsonLLMConfigRepository(ILLMConfigRepository):
    def __init__(self, data_dir=Path(__file__).parent.parent.parent.parent / "data") -> None:
        self._path = Path(data_dir) / "llm_config.json"
        self._path.parent.mkdir(parents=True, exist_ok=True)

    def get_config(self) -> LLMConfig:
        if not self._path.exists():
            return self._from_dict(_DEFAULT_CONFIG)
        return self._from_dict(json.loads(self._path.read_text(encoding="utf-8")))

    def save_config(self, config: LLMConfig) -> None:
        payload = json.dumps(dataclasses.asdict(config), indent=2, ensure_ascii=False)
        tmp_path = self._path.with_suffix(".json.tmp")
        fd = os.open(tmp_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(payload)
            os.chmod(tmp_path, 0o600)
            os.replace(tmp_path, self._path)
        except Exception:
            tmp_path.unlink(missing_ok=True)
            raise

    def _from_dict(self, data: dict) -> LLMConfig:
        providers = {
            k: ProviderSettings(
                model=v["model"],
                base_url=v["base_url"],
                api_key=v.get("api_key"),
            )
            for k, v in data["providers"].items()
        }
        return LLMConfig(selected_provider=data["selected_provider"], providers=providers)

from urllib.parse import urlparse
import requests
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, model_validator
from domain.entities.llm_config import LLMConfig, ProviderSettings
from infrastructure.persistence.api_key_resolver import ApiKeySource, resolve_api_key
from infrastructure.persistence.json_llm_config_repository import JsonLLMConfigRepository

router = APIRouter(prefix="/api", tags=["llm_config"])
_llm_config_repo = JsonLLMConfigRepository()
_ALLOWED_PROVIDERS = frozenset({"anthropic", "openai", "google", "ollama"})


def _validate_http_url(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("base_url must be a valid http or https URL")
    return url


class ProviderSettingsRequest(BaseModel):
    model: str | None
    base_url: str | None = None
    api_key: str | None = None
    clear_api_key: bool = False


class LLMConfigRequest(BaseModel):
    selected_provider: str
    providers: dict[str, ProviderSettingsRequest]

    @model_validator(mode="after")
    def validate_providers(self) -> "LLMConfigRequest":
        if self.selected_provider not in _ALLOWED_PROVIDERS:
            raise ValueError(f"Unsupported provider: {self.selected_provider}")
        if self.selected_provider not in self.providers:
            raise ValueError("selected_provider must exist in providers")
        for name, settings in self.providers.items():
            if name not in _ALLOWED_PROVIDERS:
                raise ValueError(f"Unsupported provider: {name}")
            if name == "ollama":
                if settings.base_url is not None and settings.base_url.strip():
                    _validate_http_url(settings.base_url.strip())
            elif settings.base_url is not None:
                raise ValueError(f"base_url is not supported for provider: {name}")
        return self


class ProviderSettingsResponse(BaseModel):
    model: str | None
    base_url: str | None
    api_key_set: bool
    api_key_source: ApiKeySource = None


class LLMConfigResponse(BaseModel):
    selected_provider: str
    providers: dict[str, ProviderSettingsResponse]


def _to_response(config: LLMConfig) -> LLMConfigResponse:
    providers: dict[str, ProviderSettingsResponse] = {}
    for name, settings in config.providers.items():
        effective_key, source = resolve_api_key(name, settings.api_key)
        providers[name] = ProviderSettingsResponse(
            model=settings.model,
            base_url=settings.base_url,
            api_key_set=effective_key is not None,
            api_key_source=source,
        )
    return LLMConfigResponse(
        selected_provider=config.selected_provider,
        providers=providers,
    )


@router.get("/llm-config", response_model=LLMConfigResponse)
def get_llm_config() -> LLMConfigResponse:
    config = _llm_config_repo.get_config()
    return _to_response(config)


@router.put("/llm-config", response_model=LLMConfigResponse)
def put_llm_config(req: LLMConfigRequest) -> LLMConfigResponse:
    existing = _llm_config_repo.get_config()
    existing_providers = existing.providers if isinstance(existing, LLMConfig) else {}

    providers: dict[str, ProviderSettings] = {}
    for name, incoming in req.providers.items():
        existing_settings = existing_providers.get(name)
        existing_key = existing_settings.api_key if existing_settings else None

        if name == "ollama" or incoming.clear_api_key:
            stored_api_key = None
        elif incoming.api_key is not None and incoming.api_key.strip():
            stored_api_key = incoming.api_key.strip()
        else:
            stored_api_key = existing_key

        normalized_base_url = (
            incoming.base_url.strip()
            if name == "ollama" and incoming.base_url and incoming.base_url.strip()
            else None
        )
        providers[name] = ProviderSettings(
            model=incoming.model,
            base_url=normalized_base_url,
            api_key=stored_api_key,
        )

    config = LLMConfig(selected_provider=req.selected_provider, providers=providers)
    _llm_config_repo.save_config(config)
    return _to_response(config)


@router.get("/ollama-models")
def get_ollama_models(base_url: str):
    try:
        validated_url = _validate_http_url(base_url.strip())
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    try:
        resp = requests.get(f"{validated_url}/api/tags", timeout=5)
        resp.raise_for_status()
        data = resp.json()
        models = [m["name"] for m in data.get("models", [])]
        return {"models": models}
    except Exception as e:
        raise HTTPException(
            status_code=503,
            detail=f"Ollamaへの接続に失敗しました: {str(e)}",
        )

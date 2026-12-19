import logging
from urllib.parse import urlparse
import requests
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, model_validator
from domain.entities.llm_config import LLMConfig, ProviderSettings
from infrastructure.external.ollama_url import (
    get_default_ollama_base_url,
    validate_ollama_base_url,
)
from infrastructure.persistence.api_key_resolver import ApiKeySource, resolve_api_key
from infrastructure.persistence.json_llm_config_repository import JsonLLMConfigRepository

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["llm_config"])
_llm_config_repo = JsonLLMConfigRepository()
_INVALID_OLLAMA_URL_DETAIL = "許可されていないOllamaエンドポイントURLです"
_OLLAMA_CONNECTION_ERROR_DETAIL = "Ollamaへの接続に失敗しました"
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

        if name == "ollama":
            if incoming.base_url is not None and incoming.base_url != "":
                try:
                    validated_base_url: str | None = validate_ollama_base_url(incoming.base_url)
                except ValueError:
                    raise HTTPException(
                        status_code=400,
                        detail=_INVALID_OLLAMA_URL_DETAIL,
                    )
            else:
                validated_base_url = None
        else:
            validated_base_url = None

        providers[name] = ProviderSettings(
            model=incoming.model,
            base_url=validated_base_url,
            api_key=stored_api_key,
        )
    config = LLMConfig(selected_provider=req.selected_provider, providers=providers)
    _llm_config_repo.save_config(config)
    return _to_response(config)


@router.get("/ollama-models")
def get_ollama_models(base_url: str | None = None):
    target_url = base_url
    if target_url is None:
        config = _llm_config_repo.get_config()
        ollama_settings = config.providers.get("ollama")
        target_url = (
            ollama_settings.base_url
            if ollama_settings is not None and ollama_settings.base_url
            else get_default_ollama_base_url()
        )

    try:
        validated_url = validate_ollama_base_url(target_url)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail=_INVALID_OLLAMA_URL_DETAIL,
        )

    try:
        resp = requests.get(
            f"{validated_url}/api/tags",
            timeout=5,
            allow_redirects=False,
        )
        if getattr(resp, "is_redirect", False) is True or (
            isinstance(resp.status_code, int) and 300 <= resp.status_code < 400
        ):
            logger.warning("Rejected redirect response from Ollama endpoint %s", validated_url)
            raise HTTPException(
                status_code=503,
                detail=_OLLAMA_CONNECTION_ERROR_DETAIL,
            )
        resp.raise_for_status()
        data = resp.json()
        models = [m["name"] for m in data.get("models", [])]
        return {"models": models}
    except HTTPException:
        raise
    except Exception:
        logger.warning("Failed to fetch Ollama models from %s", validated_url, exc_info=True)
        raise HTTPException(
            status_code=503,
            detail=_OLLAMA_CONNECTION_ERROR_DETAIL,
        )

import dataclasses
import logging
import requests
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from domain.entities.llm_config import LLMConfig, ProviderSettings
from infrastructure.external.ollama_url import (
    get_default_ollama_base_url,
    validate_ollama_base_url,
)
from infrastructure.persistence.json_llm_config_repository import JsonLLMConfigRepository

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["llm_config"])
_llm_config_repo = JsonLLMConfigRepository()
_INVALID_OLLAMA_URL_DETAIL = "許可されていないOllamaエンドポイントURLです"
_OLLAMA_CONNECTION_ERROR_DETAIL = "Ollamaへの接続に失敗しました"


class ProviderSettingsRequest(BaseModel):
    model: str | None
    base_url: str | None
    api_key: str | None = None


class LLMConfigRequest(BaseModel):
    selected_provider: str
    providers: dict[str, ProviderSettingsRequest]


@router.get("/llm-config")
def get_llm_config():
    config = _llm_config_repo.get_config()
    return dataclasses.asdict(config)


@router.put("/llm-config")
def put_llm_config(req: LLMConfigRequest):
    providers: dict[str, ProviderSettings] = {}
    for k, v in req.providers.items():
        if k == "ollama":
            if v.base_url is not None and v.base_url != "":
                try:
                    validated_base_url: str | None = validate_ollama_base_url(v.base_url)
                except ValueError:
                    raise HTTPException(
                        status_code=400,
                        detail=_INVALID_OLLAMA_URL_DETAIL,
                    )
            else:
                validated_base_url = None
        else:
            validated_base_url = None
        providers[k] = ProviderSettings(
            model=v.model,
            base_url=validated_base_url,
            api_key=v.api_key,
        )
    config = LLMConfig(selected_provider=req.selected_provider, providers=providers)
    _llm_config_repo.save_config(config)
    return dataclasses.asdict(config)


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

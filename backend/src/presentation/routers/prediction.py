from pathlib import Path
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from application.use_cases.predict_use_case import PredictUseCase
from domain.entities.llm_config import LLMConfig, ProviderSettings
from infrastructure.persistence.api_key_resolver import resolve_api_key
from infrastructure.persistence.json_usage_repository import JsonUsageRepository
from infrastructure.persistence.json_llm_config_repository import JsonLLMConfigRepository
from infrastructure.persistence.yaml_prompt_config_repository import YamlPromptConfigRepository
from infrastructure.external.litellm_client import LiteLLMClient
from infrastructure.external.ollama_url import validate_ollama_base_url
import application.state.scraping_state as _state

router = APIRouter(prefix="/api", tags=["prediction"])
_usage_repo = JsonUsageRepository()
_llm_config_repo = JsonLLMConfigRepository()
_prompt_config_repo = YamlPromptConfigRepository(Path(__file__).parent.parent.parent.parent / "config" / "prompts.yaml")


class PredictRequest(BaseModel):
    opponent_party: list[str]
    my_party: list[str]


@router.post("/predict")
def predict(req: PredictRequest):
    if _state.selected_date:
        usage_data = _usage_repo.get_usage_data_by_date(_state.selected_date)
    else:
        usage_data = _usage_repo.get_usage_data()

    if usage_data is None:
        raise HTTPException(
            status_code=400,
            detail="使用率データがありません。先にデータを取得してください。",
        )

    config = _llm_config_repo.get_config()
    provider = config.selected_provider
    provider_settings = config.providers.get(provider)
    if provider_settings is None or provider_settings.model is None:
        raise HTTPException(
            status_code=400,
            detail="LLMのモデルが設定されていません。設定ページでモデルを選択してください。",
        )
    effective_api_key, _ = resolve_api_key(provider, provider_settings.api_key)
    if provider != "ollama" and effective_api_key is None:
        raise HTTPException(
            status_code=400,
            detail="APIキーが設定されていません。環境変数（.env）または設定ページでAPIキーを設定してください。",
        )
    effective_base_url = provider_settings.base_url
    if provider == "ollama" and provider_settings.base_url:
        try:
            effective_base_url = validate_ollama_base_url(provider_settings.base_url)
        except ValueError:
            raise HTTPException(
                status_code=400,
                detail="許可されていないOllamaエンドポイントURLです",
            )

    effective_config = LLMConfig(
        selected_provider=provider,
        providers={
            **config.providers,
            provider: ProviderSettings(
                model=provider_settings.model,
                base_url=effective_base_url,
                api_key=effective_api_key,
            ),
        },
    )
    llm_client = LiteLLMClient(effective_config)
    use_case = PredictUseCase(llm_client=llm_client, prompt_config_repo=_prompt_config_repo)
    return use_case.predict(
        opponent_party=req.opponent_party,
        my_party=req.my_party,
        usage_data=usage_data,
    )

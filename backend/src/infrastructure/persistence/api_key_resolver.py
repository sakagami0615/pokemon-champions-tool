import os
from typing import Literal

ApiKeySource = Literal["env", "config"] | None

PROVIDER_API_KEY_ENV_VARS: dict[str, tuple[str, ...]] = {
    "openai": ("OPENAI_API_KEY",),
    "anthropic": ("ANTHROPIC_API_KEY",),
    "google": ("GEMINI_API_KEY", "GOOGLE_API_KEY"),
    "ollama": (),
}


def get_env_api_key(provider: str) -> str | None:
    for env_name in PROVIDER_API_KEY_ENV_VARS.get(provider, ()):
        value = os.environ.get(env_name)
        if value and value.strip():
            return value.strip()
    return None


def resolve_api_key(
    provider: str, stored_api_key: str | None
) -> tuple[str | None, ApiKeySource]:
    env_key = get_env_api_key(provider)
    if env_key is not None:
        return env_key, "env"
    if isinstance(stored_api_key, str) and stored_api_key.strip():
        return stored_api_key.strip(), "config"
    return None, None

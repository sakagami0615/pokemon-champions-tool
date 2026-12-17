export type Provider = 'anthropic' | 'openai' | 'google' | 'ollama'
export type ApiKeySource = 'env' | 'config' | null

export interface ProviderSettings {
  model: string | null
  base_url: string | null
  api_key_set: boolean
  api_key_source: ApiKeySource
}

export interface LLMConfig {
  selected_provider: Provider
  providers: Record<Provider, ProviderSettings>
}

export interface ProviderSettingsUpdate {
  model: string | null
  base_url: string | null
  api_key?: string | null
  clear_api_key?: boolean
}

export interface LLMConfigUpdate {
  selected_provider: Provider
  providers: Record<Provider, ProviderSettingsUpdate>
}

export const PROVIDER_LABELS: Record<Provider, string> = {
  anthropic: 'Anthropic',
  openai: 'OpenAI',
  google: 'Google',
  ollama: 'Ollama',
}

export const PROVIDER_MODELS: Record<Provider, string[]> = {
  anthropic: ['claude-opus-4-7', 'claude-sonnet-4-6', 'claude-haiku-4-5'],
  openai: ['gpt-4o', 'gpt-4o-mini', 'o1', 'o1-mini'],
  google: ['gemini-2.5-pro', 'gemini-2.0-flash', 'gemini-1.5-flash'],
  ollama: [],
}

export const PROVIDERS: Provider[] = ['openai', 'anthropic', 'google', 'ollama']

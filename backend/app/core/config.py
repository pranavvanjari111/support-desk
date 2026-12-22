from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    mongo_uri: str = "mongodb://localhost:27017"
    mongo_db: str = "support"
    cors_origins: str = "http://localhost:5173"
    llm_provider: str = "openai"
    llm_model: str = "gpt-4o-mini"
    openai_api_key: str = ""
    embed_model: str = "text-embedding-3-small"
    min_score: float = 0.25
    environment: str = "development"
    app_password: str = ""
    hourly_limit: int = 100
    approval_limit: int = 5000
    ollama_url: str = "http://localhost:11434"


settings = Settings()

from pydantic_settings import BaseSettings
from typing import Optional

class Settings(BaseSettings):
    # App Configuration
    app_name: str = "RAG Evaluator API"
    version: str = "1.0.0"
    debug: bool = False

    # Database Configuration
    mongo_uri: str
    database_name: str

    # JWT Configuration
    jwt_secret: str
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    reset_token_expire_minutes: int = 10

    # Email Configuration (implicit TLS / SMTP-over-SSL)
    smtp_host: Optional[str] = None
    smtp_port: int = 465
    smtp_secure: bool = True
    smtp_user: Optional[str] = None
    smtp_pass: Optional[str] = None
    mail_from: Optional[str] = None

    # AI Configuration
    gemini_api_key: Optional[str] = None
    # Retrieval uses GEMINI_MODEL_NAME; generation evaluation has an independent judge model.
    gemini_model_name: str = "gemini-2.5-flash"
    generation_gemini_model_name: str = "gemini-3.5-flash-lite"

    # Groq Configuration (secondary LLM judge)
    groq_api_key: Optional[str] = None
    groq_model_name: str = "llama-3.3-70b-versatile"

    # OpenAI Configuration
    openai_api_key: Optional[str] = None
    openai_model_name: str = "gpt-4o-mini"

    # CORS Configuration
    cors_origins: list = ["*"]
    cors_credentials: bool = False
    cors_methods: list = ["*"]
    cors_headers: list = ["*"]

    # Ignore retired provider variables during a local configuration migration.
    model_config = {"env_file": ".env", "case_sensitive": False, "extra": "ignore"}

# Create global settings instance
settings = Settings()

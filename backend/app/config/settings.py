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

    # Email Configuration
    sendgrid_api_key: Optional[str] = None
    sendgrid_from_email: Optional[str] = None

    # AI Configuration
    gemini_api_key: Optional[str] = None
    gemini_model_name: str = "gemini-2.5-flash"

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

    model_config = {"env_file": ".env", "case_sensitive": False}

# Create global settings instance
settings = Settings()
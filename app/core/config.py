import os
from typing import List, Optional
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import model_validator
import uuid


class Settings(BaseSettings):
    PROJECT_NAME: str = "EngineeringOS AI Auth Service"
    VERSION: str = "1.0.0"
    API_V1_STR: str = "/api/v1"
    DEBUG: bool = False
    ENVIRONMENT: str = "development"

    # Security & JWT
    JWT_SECRET_KEY: str = "SUPER_SECRET_CHANGE_ME_IN_PRODUCTION_0987654321"
    JWT_REFRESH_SECRET_KEY: str = "SUPER_SECRET_REFRESH_CHANGE_ME_IN_PRODUCTION_1234567890"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # CORS
    ALLOWED_ORIGINS: List[str] = ["http://localhost:3000", "http://localhost:8000"]

    # Database Settings
    POSTGRES_SERVER: str = "localhost"
    POSTGRES_PORT: int = 5432
    POSTGRES_USER: str = "postgres"
    POSTGRES_PASSWORD: str = "postgres"
    POSTGRES_DB: str = "engineering_os_auth"
    DATABASE_URL: Optional[str] = None

    @field_validator("DATABASE_URL", mode="before")
    def assemble_db_connection(cls, v: Optional[str], values) -> str:
        if isinstance(v, str) and v:
            return v
        server = values.data.get("POSTGRES_SERVER", "localhost")
        port = values.data.get("POSTGRES_PORT", 5432)
        user = values.data.get("POSTGRES_USER", "postgres")
        password = values.data.get("POSTGRES_PASSWORD", "postgres")
        db = values.data.get("POSTGRES_DB", "engineering_os_auth")
        return f"postgresql+asyncpg://{user}:{password}@{server}:{port}/{db}"

    # Redis Settings
    REDIS_HOST: str = "localhost"
    REDIS_PORT: int = 6379
    REDIS_URL: Optional[str] = None

    @field_validator("REDIS_URL", mode="before")
    def assemble_redis_connection(cls, v: Optional[str], values) -> str:
        if isinstance(v, str) and v:
            return v
        host = values.data.get("REDIS_HOST", "localhost")
        port = values.data.get("REDIS_PORT", 6379)
        return f"redis://{host}:{port}/0"

    # Neo4j Graph Settings
    NEO4J_URI: str = "bolt://localhost:7687"
    NEO4J_USER: str = "neo4j"
    NEO4J_PASSWORD: str = "password123"

    # OpenAI AI Agent Settings
    OPENAI_API_KEY: str = "sk-placeholder_openai_api_key_12345"
    OPENAI_MODEL: str = "gpt-4o"
    INTEGRATION_ENCRYPTION_KEY: str = ""

    # GitHub App & OAuth Configuration
    GITHUB_CLIENT_ID: str = ""
    GITHUB_CLIENT_SECRET: str = ""
    GITHUB_REDIRECT_URI: str = "http://localhost:3000/oauth/callback?provider=github"
    GITHUB_APP_ID: str = "123456"
    GITHUB_APP_PRIVATE_KEY: str = ""
    GITHUB_WEBHOOK_SECRET: str = ""
    SLACK_SIGNING_SECRET: str = ""
    SLACK_WEBHOOK_URL: str = ""
    TEAMS_WEBHOOK_URL: str = ""
    GITHUB_NOTIFICATION_TOKEN: str = ""
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_EMAIL: str = ""
    NOTIFICATION_EMAILS: List[str] = []
    JIRA_WEBHOOK_TOKEN: str = ""
    JIRA_STORY_POINTS_FIELD: str = "customfield_10016"
    PROMETHEUS_WEBHOOK_TOKEN: str = ""
    GRAFANA_WEBHOOK_TOKEN: str = ""
    TELEMETRY_ORG_ID: Optional[uuid.UUID] = None

    # Google OAuth
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    GOOGLE_REDIRECT_URI: str = "http://localhost:3000/oauth/callback?provider=google"

    # Microsoft OAuth
    MICROSOFT_CLIENT_ID: str = ""
    MICROSOFT_CLIENT_SECRET: str = ""
    MICROSOFT_TENANT_ID: str = "common"
    MICROSOFT_REDIRECT_URI: str = "http://localhost:3000/oauth/callback?provider=microsoft"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True
    )

    @model_validator(mode="after")
    def validate_production_secrets(self):
        if self.ENVIRONMENT.lower() in {"production", "prod"}:
            invalid = [
                name for name, value in (
                    ("JWT_SECRET_KEY", self.JWT_SECRET_KEY),
                    ("JWT_REFRESH_SECRET_KEY", self.JWT_REFRESH_SECRET_KEY),
                    ("POSTGRES_PASSWORD", self.POSTGRES_PASSWORD),
                    ("NEO4J_PASSWORD", self.NEO4J_PASSWORD),
                    ("GITHUB_WEBHOOK_SECRET", self.GITHUB_WEBHOOK_SECRET),
                    ("INTEGRATION_ENCRYPTION_KEY", self.INTEGRATION_ENCRYPTION_KEY),
                )
                if not value or "CHANGE_ME" in value or "placeholder" in value.lower() or "REPLACE_ME" in value
            ]
            if invalid:
                raise ValueError("Production secrets must be set to non-placeholder values: " + ", ".join(invalid))
        return self


settings = Settings()

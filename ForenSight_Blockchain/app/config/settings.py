
from pathlib import Path

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "ForenSight Blockchain Integrity Module"
    APP_VERSION: str = "1.0.0"
    ENV: str = "development"
    API_V1_PREFIX: str = "/api/v1"

    DATABASE_URL: str = "sqlite:///./data/database/forensight_ledger.db"

    EVIDENCE_STORAGE_DIR: Path = Path("./data/evidence")

    MAX_UPLOAD_SIZE_BYTES: int = Field(
        default=104_857_600,
        gt=0,
    )

    SIGNING_PRIVATE_KEY_PATH: Path = Path(
        "./data/keys/node_signing_key.pem"
    )

    SIGNING_PUBLIC_KEY_PATH: Path = Path(
        "./data/keys/node_signing_key.pub"
    )

    KEY_ID: str = "forensight-node-key-01"

    DEV_API_KEYS: str = (
        "dev-admin-key:actor-admin-01:admin,"
        "dev-examiner-key:actor-examiner-01:examiner,"
        "dev-auditor-key:actor-auditor-01:auditor,"
        "dev-svc-key:spring-backend-svc:service"
    )

    ANCHORING_ENABLED: bool = False
    ANCHORING_PROVIDER: str = "none"
    ANCHORING_ENDPOINT: str = ""

    ANCHORING_TIMEOUT_SECONDS: float = Field(
        default=10.0,
        gt=0,
    )

    @field_validator("ENV")
    @classmethod
    def validate_environment(cls, value: str) -> str:
        value = value.strip().lower()

        allowed = {
            "development",
            "testing",
            "staging",
            "production",
        }

        if value not in allowed:
            raise ValueError(
                f"ENV must be one of: {', '.join(sorted(allowed))}"
            )

        return value

    @field_validator("API_V1_PREFIX")
    @classmethod
    def validate_api_prefix(cls, value: str) -> str:
        value = value.strip()

        if not value.startswith("/"):
            raise ValueError("API_V1_PREFIX must start with '/'.")

        if value != "/" and value.endswith("/"):
            value = value.rstrip("/")

        return value

    @field_validator("KEY_ID")
    @classmethod
    def validate_key_id(cls, value: str) -> str:
        value = value.strip()

        if not value:
            raise ValueError("KEY_ID cannot be empty.")

        return value

    @model_validator(mode="after")
    def validate_production_configuration(self):
        if self.ENV == "production":
            configured_keys = [
                item.strip()
                for item in self.DEV_API_KEYS.split(",")
                if item.strip()
            ]

            if not configured_keys:
                raise ValueError(
                    "Production requires configured API credentials."
                )

            if any(
                item.split(":", 1)[0].startswith("dev-")
                for item in configured_keys
                if ":" in item
            ):
                raise ValueError(
                    "Development API keys cannot be used in production."
                )

            if self.ANCHORING_ENABLED and (
                self.ANCHORING_PROVIDER.strip().lower() == "none"
            ):
                raise ValueError(
                    "An anchoring provider must be configured when anchoring is enabled."
                )

        return self


settings = Settings()

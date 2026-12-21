"""Central application configuration for SmartDMS."""

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import AliasChoices

from app.environment import selected_env_file


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=selected_env_file(),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = "SmartDMS"

    # JWT authentication
    smartdms_jwt_secret: str = Field(
        default="",
        validation_alias=AliasChoices("SMARTDMS_JWT_SECRET"),
    )

    # Database
    database_url: str = "postgresql://smartdms:smartdms@localhost:5432/smartdms"
    task_writes_enabled: bool = False
    task_writes_database: str = "smartdms_test_clean"
    protected_database_names: set[str] = {"smartdms_rebuild", "smartdms_test"}
    migrations_enabled: bool = False
    migration_database_name: str = "smartdms_test_clean"

    # OpenSearch
    opensearch_host: str = "localhost"
    opensearch_port: int = 9200
    opensearch_user: str = ""
    opensearch_password: str = ""
    opensearch_use_ssl: bool = False
    opensearch_verify_certs: bool = False

    opensearch_index_documents: str = Field(
        default="smartdms_documents",
        validation_alias=AliasChoices(
            "OPENSEARCH_INDEX_DOCUMENTS",
            "OPENSEARCH_INDEX",
        ),
    )

    opensearch_index_chunks: str = "smartdms_document_chunks"

    # File storage
    vault_root: str = Field(
        default="./uploads",
        validation_alias=AliasChoices("SMARTDMS_VAULT_ROOT", "VAULT_ROOT", "UPLOAD_DIR"),
    )

    max_file_size: int = 50 * 1024 * 1024

    # Backward-compatible settings names
    @property
    def opensearch_index(self) -> str:
        return self.opensearch_index_documents

    @property
    def upload_dir(self) -> str:
        return self.vault_root

    @property
    def DATABASE_URL(self) -> str:
        return self.database_url

    @property
    def UPLOAD_DIR(self) -> str:
        return self.vault_root

    @property
    def MAX_FILE_SIZE(self) -> int:
        return self.max_file_size


settings = Settings()

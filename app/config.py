import os
from functools import lru_cache

from dotenv import load_dotenv

load_dotenv()


class Settings:
    """Environment-backed configuration. Secrets are never embedded in the frontend."""

    def __init__(self) -> None:
        self.app_name = os.getenv("APP_NAME", "OpenBridge")
        self.environment = os.getenv("APP_ENV", "development").lower()
        self.nvidia_api_key = os.getenv("NVIDIA_API_KEY", "").strip()
        self.nvidia_base_url = os.getenv(
            "NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1"
        ).rstrip("/")
        self.nvidia_model = os.getenv(
            "NVIDIA_MODEL", "nvidia/nemotron-3-ultra-550b-a55b"
        ).strip()
        self.nvidia_max_tokens = int(os.getenv("NVIDIA_MAX_TOKENS", "12288"))
        self.nvidia_temperature = float(os.getenv("NVIDIA_TEMPERATURE", "0.35"))
        self.nvidia_enable_thinking = os.getenv("NVIDIA_ENABLE_THINKING", "true").lower() == "true"
        self.database_url = os.getenv("DATABASE_URL", "sqlite:///./openbridge.db").strip()
        self.secret_key = os.getenv("SECRET_KEY", "local-development-only-change-before-deploy").strip()
        self.session_days = max(1, min(int(os.getenv("SESSION_DAYS", "14")), 30))
        self.daily_ai_limit = max(1, min(int(os.getenv("DAILY_AI_LIMIT", "35")), 500))
        self.daily_global_ai_limit = max(1, min(int(os.getenv("DAILY_GLOBAL_AI_LIMIT", "500")), 100000))
        self.github_api_base = os.getenv("GITHUB_API_BASE", "https://api.github.com").rstrip("/")
        self.max_repo_files = int(os.getenv("MAX_REPO_FILES", "45"))
        self.max_file_bytes = int(os.getenv("MAX_FILE_BYTES", "90000"))
        self.max_context_chars = int(os.getenv("MAX_CONTEXT_CHARS", "100000"))
        self.snapshot_ttl_seconds = int(os.getenv("SNAPSHOT_TTL_SECONDS", "3600"))

        if self.environment == "production":
            if len(self.secret_key) < 32 or self.secret_key == "local-development-only-change-before-deploy":
                raise ValueError("Configure SECRET_KEY com pelo menos 32 caracteres em produção.")
            if self.database_url.startswith("sqlite:"):
                raise ValueError(
                    "Configure DATABASE_URL com PostgreSQL em produção para manter contas e projetos após reinícios."
                )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()

import os
from functools import lru_cache

from dotenv import load_dotenv

load_dotenv()


class Settings:
    """Environment-backed application settings."""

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
        self.nvidia_max_tokens = int(os.getenv("NVIDIA_MAX_TOKENS", "8192"))
        self.nvidia_temperature = float(os.getenv("NVIDIA_TEMPERATURE", "0.6"))
        self.nvidia_enable_thinking = (
            os.getenv("NVIDIA_ENABLE_THINKING", "true").lower() == "true"
        )
        self.openbridge_access_token = os.getenv(
            "OPENBRIDGE_ACCESS_TOKEN", ""
        ).strip()
        self.github_api_base = os.getenv(
            "GITHUB_API_BASE", "https://api.github.com"
        ).rstrip("/")
        self.max_repo_files = int(os.getenv("MAX_REPO_FILES", "30"))
        self.max_file_bytes = int(os.getenv("MAX_FILE_BYTES", "70000"))
        self.max_context_chars = int(os.getenv("MAX_CONTEXT_CHARS", "65000"))
        self.snapshot_ttl_seconds = int(os.getenv("SNAPSHOT_TTL_SECONDS", "1800"))


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()

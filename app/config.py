from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent

# 兼容 OpenAI 协议的常用服务预设，可通过 KB_LLM_PROVIDER 切换。
LLM_PRESETS: dict[str, dict[str, str]] = {
    "openai": {
        "base_url": "https://api.openai.com/v1",
        "model": "gpt-4o-mini",
    },
    "deepseek": {
        "base_url": "https://api.deepseek.com/v1",
        "model": "deepseek-chat",
    },
    "qwen": {
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "model": "qwen-plus",
    },
    "moonshot": {
        "base_url": "https://api.moonshot.cn/v1",
        "model": "moonshot-v1-8k",
    },
    "zhipu": {
        "base_url": "https://open.bigmodel.cn/api/paas/v4",
        "model": "glm-4-flash",
    },
    "ollama": {
        "base_url": "http://localhost:11434/v1",
        "model": "qwen2.5:7b",
    },
    "anthropic": {
        "base_url": "https://api.anthropic.com/v1",
        "model": "claude-sonnet-5",
    },
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="KB_",
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "企业知识库智能问答与工单处理 Agent"
    env: str = "demo"
    host: str = "0.0.0.0"
    port: int = 8000

    data_dir: Path = BASE_DIR / "data"

    # LLM：默认 mock，无需任何外部 Key 即可完整演示。
    llm_provider: str = "mock"
    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = ""
    llm_temperature: float = 0.1
    llm_timeout: float = 45.0
    llm_fallback_to_mock: bool = True

    # 向量化：local 为内置确定性中文哈希向量，离线可用；也可切换 OpenAI 兼容 embeddings。
    embedding_provider: str = "local"
    embedding_dim: int = 1024
    embedding_model: str = "text-embedding-3-small"
    embedding_base_url: str = ""
    embedding_api_key: str = ""

    vector_store: str = "auto"  # auto | chroma | local
    collection_name: str = "enterprise_knowledge"

    chunk_size: int = 480
    chunk_overlap: int = 80
    top_k: int = 4
    candidate_k: int = 16
    min_relevance: float = 0.2

    max_retries: int = 2
    history_turns: int = 6

    auto_ingest: bool = True
    seed_demo: bool = True
    demo_open_approval: bool = True

    @property
    def docs_dir(self) -> Path:
        return self.data_dir / "docs"

    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "app.db"

    @property
    def chroma_dir(self) -> Path:
        return self.data_dir / "chroma"

    @property
    def local_vectors_path(self) -> Path:
        return self.data_dir / "local_vectors.json"

    def ensure_dirs(self) -> None:
        for path in (self.data_dir, self.docs_dir, self.uploads_dir):
            path.mkdir(parents=True, exist_ok=True)

    def llm_profile(self) -> dict[str, str]:
        preset = LLM_PRESETS.get(self.llm_provider, {})
        base_url = self.llm_base_url or preset.get("base_url", "")
        model = self.llm_model or preset.get("model", "")
        return {
            "provider": self.llm_provider,
            "base_url": base_url.rstrip("/"),
            "api_key": self.llm_api_key,
            "model": model,
        }

    @property
    def llm_ready(self) -> bool:
        if self.llm_provider == "mock":
            return False
        profile = self.llm_profile()
        if not profile["base_url"] or not profile["model"]:
            return False
        if self.llm_provider == "ollama":
            return True
        return bool(profile["api_key"])

    def embedding_profile(self) -> dict[str, str]:
        profile = self.llm_profile()
        return {
            "provider": self.embedding_provider,
            "base_url": (self.embedding_base_url or profile["base_url"]).rstrip("/"),
            "api_key": self.embedding_api_key or profile["api_key"],
            "model": self.embedding_model,
        }


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_dirs()
    return settings


settings = get_settings()

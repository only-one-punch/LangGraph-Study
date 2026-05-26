from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # App
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    log_level: str = "info"

    # OpenAI（支持兼容接口如 DashScope）
    openai_api_key: str = ""
    openai_model: str = "gpt-4o"
    openai_base_url: str = ""

    # PostgreSQL
    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5433/agent_harness"
    postgres_user: str = "postgres"
    postgres_password: str = "postgres"
    postgres_db: str = "agent_harness"

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # LangSmith
    langchain_tracing_v2: bool = False
    langchain_api_key: str = ""
    langchain_project: str = "agent-team-harness"

    # Docker Sandbox（P5）
    sandbox_enabled: bool = True
    sandbox_docker_image: str = "python:3.11-slim"
    sandbox_timeout_seconds: int = 30
    sandbox_max_memory_mb: int = 512
    sandbox_cpu_cores: float = 0.5
    sandbox_workspace_base: str = "sandbox/workspaces"

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8", "extra": "ignore"}


settings = Settings()

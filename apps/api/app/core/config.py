from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # App
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    log_level: str = "info"

    # OpenAI
    openai_api_key: str = ""
    openai_model: str = "gpt-4o"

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

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()

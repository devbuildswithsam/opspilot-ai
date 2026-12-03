"""Application settings, read from environment variables.

pydantic-settings looks for each field in this order:
  1. a real environment variable (e.g. APP_ENV=production)
  2. a line in the .env file
  3. the default written below

Field names map to UPPER_CASE variables: `app_env` <- `APP_ENV`.
Never hard-code secrets or URLs anywhere else. Add them here as settings.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal, Self

from pydantic import BaseModel, Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL, make_url


class RedactionRuleSetting(BaseModel):
    """A custom redaction rule. Checked at startup, so a typo fails fast."""

    name: str
    pattern: str

    @model_validator(mode="after")
    def _valid_rule(self) -> Self:
        # Imported here: the redaction module is the one place that knows the rules.
        from app.preprocessing.redaction import custom_rule

        custom_rule(self.name, self.pattern)  # raises ValueError if invalid
        return self


class LlmPrice(BaseModel):
    """Price of one model, in USD per million tokens."""

    input: float = Field(ge=0)
    output: float = Field(ge=0)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        # Look for .env in the current folder and in the repo root, so it works
        # whether you start the app from backend/ or from the project root.
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        # .env holds settings for other tools too (e.g. Docker Compose);
        # ignore the ones this class doesn't define instead of failing.
        extra="ignore",
        # Treat `APP_ENV=` (empty, as copied from .env.example) as "not set",
        # so the default is used instead of failing validation.
        env_ignore_empty=True,
    )

    # --- App ---------------------------------------------------------------
    app_name: str = "OpsPilot AI"
    app_env: Literal["development", "test", "production"] = "development"

    # --- Database ----------------------------------------------------------
    # Option A: one full URL, e.g. postgresql+psycopg://user:pass@host:5432/db
    database_url: str | None = None

    # Option B (local development): the same parts docker-compose.yml uses.
    # These defaults only work against the local Docker database. In
    # production DATABASE_URL is required (see the check below).
    postgres_user: str = "opspilot"
    postgres_password: SecretStr = SecretStr("opspilot")  # SecretStr: hidden when printed
    postgres_db: str = "opspilot"
    # 127.0.0.1, not "localhost": docker-compose.yml publishes the port on IPv4
    # only, and "localhost" would also try IPv6 (::1) first, doubling the wait
    # when the database is down (about 2s per address on Windows).
    postgres_host: str = "127.0.0.1"
    postgres_port: int = 5432

    # Fail fast instead of hanging when the database is unreachable.
    db_connect_timeout_seconds: int = 2

    # --- Audit log ---------------------------------------------------------
    # Name recorded as the "actor" of every change until user login exists.
    audit_default_actor: str = Field(default="local-engineer", min_length=1, max_length=100)

    # --- Sample data -------------------------------------------------------
    # Folder with the synthetic sample data (sample_data/ in the repo root).
    # The default works both from a checkout (backend/app/core/config.py ->
    # repo root) and in the Docker image (/app/app/core/config.py -> /), where
    # docker-compose.yml mounts the folder at /sample_data.
    sample_data_dir: Path = Path(__file__).resolve().parents[3] / "sample_data"

    # --- Evaluation (OPS-34) ------------------------------------------------
    # Folder with the evaluation set (evaluation/ in the repo root); the
    # scenarios are in its scenarios/ subfolder.
    evaluation_dir: Path = Path(__file__).resolve().parents[3] / "evaluation"

    # --- Log uploads -------------------------------------------------------
    # Folder for uploaded log files, one subfolder per incident. Default: the
    # repo's uploads/ (git-ignored). docker-compose.yml uses a volume instead.
    upload_dir: Path = Path(__file__).resolve().parents[3] / "uploads"
    # Largest accepted log file, in bytes. Default 20 MB.
    log_upload_max_bytes: int = Field(default=20 * 1024 * 1024, gt=0)

    # --- Redaction ---------------------------------------------------------
    # Redaction always runs before text goes to an LLM or embedding provider;
    # there is deliberately no setting to turn it off.
    # Also replace IPv4 addresses? Off by default: IPs are often the evidence.
    redaction_redact_ips: bool = False
    # Extra rules, as JSON: [{"name": "EMPLOYEE_ID", "pattern": "\\bEMP-\\d{6}\\b"}]
    redaction_custom_rules: list[RedactionRuleSetting] = Field(default_factory=list)

    # --- Evidence summary --------------------------------------------------
    # Largest evidence summary (the pack sent to the LLM from P3), in
    # characters. Roughly 4 characters per token: 12,000 is about 3,000 tokens.
    evidence_summary_max_chars: int = Field(default=12_000, ge=2_000, le=200_000)

    # --- LLM provider (ADR 0008) --------------------------------------------
    # "mock" needs no key or network: a built-in fake that answers in the right
    # format. "openai_compatible" talks to any OpenAI-style Chat Completions
    # API: Gemini, Groq, a local Ollama, ... chosen by the base URL below.
    llm_provider: Literal["mock", "openai_compatible"] = "mock"
    # e.g. https://generativelanguage.googleapis.com/v1beta/openai
    #      https://api.groq.com/openai/v1  ·  http://localhost:11434/v1 (Ollama)
    llm_base_url: str | None = None
    llm_model: str | None = None
    # Not needed for a local Ollama. Kept on the backend only, never logged.
    llm_api_key: SecretStr | None = None
    # How to ask for JSON: "json_schema" (the provider enforces our schema),
    # "json_object" (any JSON; the schema goes into the prompt) or "none".
    llm_json_mode: Literal["json_schema", "json_object", "none"] = "json_schema"
    llm_timeout_seconds: float = Field(default=60, gt=0, le=600)
    # Extra attempts after a rate limit (429), server error (5xx) or timeout.
    llm_max_retries: int = Field(default=2, ge=0, le=5)
    llm_temperature: float = Field(default=0.0, ge=0, le=2)
    llm_max_output_tokens: int = Field(default=4096, ge=256, le=65_536)
    # Prices to estimate cost, in USD per million tokens, by model name:
    # {"llama-3.3-70b-versatile": {"input": 0.59, "output": 0.79}}. Free tiers
    # and unknown models count as 0.
    llm_prices: dict[str, LlmPrice] = Field(default_factory=dict)

    # --- Background jobs (ADR 0009) ------------------------------------------
    # "worker": jobs wait in the jobs table until the worker process
    # (python -m app.jobs.worker) runs them. "inline": run them at once,
    # inside the request; for tests and quick experiments only.
    job_execution: Literal["worker", "inline"] = "worker"
    # How often an idle worker checks for new jobs, in seconds.
    job_poll_seconds: float = Field(default=1.0, gt=0, le=60)
    # A running job whose heartbeat is older than this (seconds) is treated as
    # interrupted when a worker starts, and marked failed so it can be retried.
    job_stale_seconds: int = Field(default=600, ge=30)

    @model_validator(mode="after")
    def _require_llm_endpoint(self) -> Self:
        if self.llm_provider == "openai_compatible" and not (self.llm_base_url and self.llm_model):
            raise ValueError(
                "LLM_BASE_URL and LLM_MODEL must be set when LLM_PROVIDER=openai_compatible."
            )
        return self

    @model_validator(mode="after")
    def _require_database_url_in_production(self) -> Self:
        if self.app_env == "production" and not self.database_url:
            raise ValueError(
                "DATABASE_URL must be set when APP_ENV=production "
                "(local development defaults are not allowed in production)."
            )
        return self

    @property
    def sqlalchemy_database_url(self) -> URL:
        """The URL SQLAlchemy connects to, always using the psycopg (v3) driver."""
        if self.database_url:
            url = make_url(self.database_url)
            # Accept plain "postgresql://..." (common in hosting dashboards)
            # and switch it to our driver.
            if url.drivername in ("postgresql", "postgres"):
                url = url.set(drivername="postgresql+psycopg")
            return url
        # URL.create escapes special characters in the password for us.
        return URL.create(
            drivername="postgresql+psycopg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )


@lru_cache
def get_settings() -> Settings:
    """Return the settings, created once and reused (cached)."""
    return Settings()

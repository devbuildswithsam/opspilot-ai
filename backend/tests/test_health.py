from fastapi.testclient import TestClient

from app import __version__
from app.core.config import Settings


def test_health_returns_ok_and_version(client: TestClient) -> None:
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": __version__}


def test_unknown_route_returns_404(client: TestClient) -> None:
    response = client.get("/api/does-not-exist")

    assert response.status_code == 404


def test_settings_read_from_environment(monkeypatch) -> None:
    # monkeypatch sets an environment variable only for this test.
    monkeypatch.setenv("APP_ENV", "production")

    settings = Settings(_env_file=None)  # ignore any local .env file

    assert settings.app_env == "production"


def test_empty_settings_fall_back_to_defaults(monkeypatch) -> None:
    # A fresh copy of .env.example has empty values like `APP_ENV=`.
    monkeypatch.setenv("APP_ENV", "")
    monkeypatch.setenv("APP_NAME", "")

    settings = Settings(_env_file=None)

    assert settings.app_name == "OpsPilot AI"
    assert settings.app_env == "development"


def test_settings_defaults(monkeypatch) -> None:
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.delenv("APP_NAME", raising=False)

    settings = Settings(_env_file=None)

    assert settings.app_name == "OpsPilot AI"
    assert settings.app_env == "development"

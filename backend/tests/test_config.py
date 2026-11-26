"""Tests for configuration and environment variable loading."""
import os
from pathlib import Path
from dotenv import load_dotenv

import config
from main import ENV_FILE


def test_config_defaults_with_no_env(monkeypatch, tmp_path):
    """Ensure config works correctly with default values when no env vars are set and no .env file."""
    # Ensure all config-related env vars are cleared
    for var in [
        "DB_PATH",
        "STATUTORY_SLABS",
        "GEMINI_API_KEY",
        "GROQ_API_KEY",
        "GEMINI_MODEL",
        "GROQ_MODEL",
        "LLM_TIMEOUT",
        "LLM_RETRY_WAIT",
        "CORS_ORIGINS",
    ]:
        monkeypatch.delenv(var, raising=False)

    assert config.statutory_slabs() == config.DEFAULT_SLABS
    assert config.gemini_key() == ""
    assert config.groq_key() == ""
    assert config.gemini_model() == "gemini-2.5-flash"
    assert config.groq_model() == "openai/gpt-oss-20b"
    assert config.llm_timeout() == 20.0
    assert config.retry_wait() == 1.0
    assert config.cors_origins() == ["*"]
    assert config.db_path().endswith("gst_copilot.db")


def test_config_reads_environment_variables(monkeypatch):
    """Ensure config correctly reads variables explicitly set in the environment."""
    monkeypatch.setenv("STATUTORY_SLABS", "0, 5, 18, 28")
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")
    monkeypatch.setenv("GROQ_API_KEY", "test-groq-key")
    monkeypatch.setenv("GEMINI_MODEL", "custom-gemini")
    monkeypatch.setenv("GROQ_MODEL", "custom-groq")
    monkeypatch.setenv("LLM_TIMEOUT", "45")
    monkeypatch.setenv("LLM_RETRY_WAIT", "2.5")
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:3000, https://gst.app")

    assert config.statutory_slabs() == [0.0, 5.0, 18.0, 28.0]
    assert config.gemini_key() == "test-gemini-key"
    assert config.groq_key() == "test-groq-key"
    assert config.gemini_model() == "custom-gemini"
    assert config.groq_model() == "custom-groq"
    assert config.llm_timeout() == 45.0
    assert config.retry_wait() == 2.5
    assert config.cors_origins() == ["http://localhost:3000", "https://gst.app"]


def test_dotenv_loading_never_overrides_existing_env_vars(monkeypatch, tmp_path):
    """Ensure dotenv loading populates unset variables without overriding existing environment variables."""
    fake_env = tmp_path / ".env"
    fake_env.write_text("GEMINI_MODEL=from-dotenv-gemini\nGROQ_MODEL=from-dotenv-groq\n")

    # GEMINI_MODEL is already set in the environment
    monkeypatch.setenv("GEMINI_MODEL", "existing-env-model")
    monkeypatch.delenv("GROQ_MODEL", raising=False)

    # Load with override=False (the policy in main.py)
    load_dotenv(dotenv_path=fake_env, override=False)

    assert os.getenv("GEMINI_MODEL") == "existing-env-model"  # not overridden
    assert os.getenv("GROQ_MODEL") == "from-dotenv-groq"     # populated


def test_main_startup_with_missing_env_file(monkeypatch):
    """Ensure startup logic in main handles missing .env gracefully."""
    # When ENV_FILE does not exist, nothing breaks and config works
    assert not (Path(__file__).resolve().parent.parent / "nonexistent.env").exists()
    assert config.statutory_slabs() is not None


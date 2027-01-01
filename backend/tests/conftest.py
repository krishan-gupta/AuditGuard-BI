"""Pytest configuration isolating session upload artifacts to a temp directory."""

from __future__ import annotations

from pathlib import Path
import pytest

from backend.core import config as core_config


@pytest.fixture(autouse=True)
def _isolate_sessions_dir(tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep tests from leaving temporary CSV uploads inside backend/.sessions."""
    tmp_sessions: Path = tmp_path_factory.mktemp("sessions")
    orig_get_settings = core_config.get_settings

    def _patched_get_settings() -> core_config.Settings:
        cfg = orig_get_settings()
        return core_config.Settings(
            llm_provider=cfg.llm_provider,
            llm_api_key=cfg.llm_api_key,
            llm_base_url=cfg.llm_base_url,
            analyst_model=cfg.analyst_model,
            critic_model=cfg.critic_model,
            baseline_model=cfg.baseline_model,
            sandbox_timeout_seconds=cfg.sandbox_timeout_seconds,
            max_execution_retries=cfg.max_execution_retries,
            max_critic_retries=cfg.max_critic_retries,
            max_upload_mb=cfg.max_upload_mb,
            cors_origins=cfg.cors_origins,
            base_dir=cfg.base_dir,
            datasets_dir=cfg.datasets_dir,
            sessions_dir=tmp_sessions,
        )

    monkeypatch.setattr(core_config, "get_settings", _patched_get_settings)
    for mod_path in ("backend.core.session_store", "backend.main"):
        try:
            mod = __import__(mod_path, fromlist=["get_settings"])
            if hasattr(mod, "get_settings"):
                monkeypatch.setattr(mod, "get_settings", _patched_get_settings)
        except Exception:
            pass

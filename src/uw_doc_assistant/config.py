"""Load configs/config.yaml and secrets from .env."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = ROOT / "configs" / "config.yaml"


def load_config(path: Path | str = DEFAULT_CONFIG) -> dict[str, Any]:
    """Return the YAML config as a dict."""
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def get_api_key(provider: str) -> str | None:
    """Read the provider's API key: environment first (.env is loaded), then Streamlit secrets.

    The key is never written to disk, logged or returned anywhere else.
    """
    load_dotenv(ROOT / ".env")
    var = {"anthropic": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY"}[provider]
    if os.environ.get(var):
        return os.environ[var]
    try:  # Streamlit Cloud (App settings -> Secrets), only inside a running Streamlit app
        import streamlit as st
        from streamlit import runtime

        return (st.secrets.get(var) or None) if runtime.exists() else None
    except Exception:  # streamlit missing or no secrets file
        return None

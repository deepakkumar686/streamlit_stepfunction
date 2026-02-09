"""
Centralized Database & AWS Configuration
=========================================
Single source of truth: .streamlit/secrets.toml

All scripts should import from here instead of
hardcoding credentials. Example usage:

    from db_config import get_db_config, get_aws_config

    db_cfg = get_db_config()          # dict ready for mysql.connector.connect()
    aws_cfg = get_aws_config()        # {"region": "us-east-1", ...}
"""

import os
import pathlib

# Python 3.11+ ships tomllib; older versions need the tomli backport
try:
    import tomllib
except ModuleNotFoundError:
    try:
        import tomli as tomllib  # pip install tomli (for Python <3.11)
    except ModuleNotFoundError:
        tomllib = None

# Resolve path relative to THIS file so it works from any working directory
_SECRETS_PATH = pathlib.Path(__file__).resolve().parent / ".streamlit" / "secrets.toml"

_secrets_cache = None


def _load_secrets() -> dict:
    """Load and cache the secrets.toml file."""
    global _secrets_cache
    if _secrets_cache is not None:
        return _secrets_cache

    if not _SECRETS_PATH.exists():
        raise FileNotFoundError(
            f"Secrets file not found at {_SECRETS_PATH}\n"
            "Copy the template and fill in your credentials:\n"
            "  cp .streamlit/secrets.toml.template .streamlit/secrets.toml"
        )

    if tomllib is None:
        raise ImportError(
            "Cannot parse TOML — install tomli for Python <3.11:\n"
            "  pip install tomli"
        )

    with open(_SECRETS_PATH, "rb") as f:
        _secrets_cache = tomllib.load(f)
    return _secrets_cache


# ── Database ─────────────────────────────────────────────────────────────────

def get_db_config() -> dict:
    """
    Return a dict of MySQL connection kwargs.
    Ready to pass directly to mysql.connector.connect(**get_db_config()).
    """
    secrets = _load_secrets()
    db = secrets["db"]
    return {
        "host": db["host"],
        "port": int(db.get("port", 3306)),
        "user": db["user"],
        "password": db["password"],
        "database": db["name"],
        "autocommit": True,
        "charset": "utf8mb4",
        "use_unicode": True,
        "connect_timeout": int(db.get("connect_timeout", 30)),
        "sql_mode": "TRADITIONAL",
    }


# ── AWS ──────────────────────────────────────────────────────────────────────

def get_aws_config() -> dict:
    """Return AWS-related settings from secrets.toml."""
    secrets = _load_secrets()
    aws = secrets.get("aws", {})
    return {
        "region": aws.get("region", "us-east-1"),
    }


# ── Athena / Preview ─────────────────────────────────────────────────────────

def get_athena_config() -> dict:
    """Return Athena preview settings from secrets.toml."""
    secrets = _load_secrets()
    athena = secrets.get("athena", {})
    return {
        "preview_base_url": athena.get(
            "preview_base_url",
            "https://app.athena.learnwith.ai/quiz-preview?contentId="
        ),
    }

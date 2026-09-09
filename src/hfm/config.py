"""Paths and config file handling for hfm."""

import json
import os
import stat
from pathlib import Path

CONFIG_DIR = Path(os.environ.get("HFM_CONFIG_DIR", Path.home() / ".config" / "hfm"))
CONFIG_FILE = CONFIG_DIR / "config.json"
TOKENS_FILE = CONFIG_DIR / "tokens.json"
AUDIT_LOG = CONFIG_DIR / "audit.log"

DEFAULT_SCOPES = "openid profile email read-repos write-repos manage-repos read-memberships"

DEFAULTS = {
    "oauth_client_id": None,
    "default_account": None,
    "allow_destructive": False,
}


def ensure_config_dir() -> Path:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    return CONFIG_DIR


def load_config() -> dict:
    config = dict(DEFAULTS)
    if CONFIG_FILE.exists():
        config.update(json.loads(CONFIG_FILE.read_text()))
    return config


def save_config(config: dict) -> None:
    ensure_config_dir()
    CONFIG_FILE.write_text(json.dumps(config, indent=2))


def load_tokens() -> dict:
    if TOKENS_FILE.exists():
        return json.loads(TOKENS_FILE.read_text())
    return {}


def save_tokens(tokens: dict) -> None:
    ensure_config_dir()
    TOKENS_FILE.write_text(json.dumps(tokens, indent=2))
    TOKENS_FILE.chmod(stat.S_IRUSR | stat.S_IWUSR)  # 0600


def audit(tool: str, account: str | None, args: dict) -> None:
    """Append one JSON line per agent-triggered action."""
    import datetime

    ensure_config_dir()
    entry = {
        "ts": datetime.datetime.now().isoformat(),
        "tool": tool,
        "account": account,
        "args": args,
    }
    with AUDIT_LOG.open("a") as f:
        f.write(json.dumps(entry) + "\n")

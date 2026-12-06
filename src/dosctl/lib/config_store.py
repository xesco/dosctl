import json
from typing import Optional

import click

from dosctl.config import CONFIG_DIR

CONFIG_FILE = CONFIG_DIR / "play_config.json"
OLD_CONFIG_FILE = CONFIG_DIR / "run_config.json"

def _migrate_config():
    """Migrate old run_config.json to play_config.json if needed."""
    if OLD_CONFIG_FILE.exists() and not CONFIG_FILE.exists():
        OLD_CONFIG_FILE.rename(CONFIG_FILE)

def load_play_config() -> dict:
    """Loads the executable configuration file."""
    _migrate_config()
    if not CONFIG_FILE.exists():
        return {}
    try:
        with open(CONFIG_FILE) as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        # If the file is corrupted or unreadable, treat it as empty
        return {}

def save_play_config(config: dict) -> None:
    """Saves the executable configuration file."""
    # Ensure the config directory exists
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)

    try:
        with open(CONFIG_FILE, "w") as f:
            json.dump(config, f, indent=2)
    except OSError as e:
        # Handle write errors gracefully
        click.echo(f"Warning: Could not save configuration: {e}", err=True)

def _key(game_id: str, scope: Optional[str]) -> str:
    """Entries are keyed '<collection>:<id>'; unscoped (legacy) entries by the bare ID."""
    return f"{scope}:{game_id}" if scope else game_id

def get_game_command(game_id: str, scope: Optional[str] = None) -> Optional[str]:
    """Gets the saved command for a game in a collection, falling back to a legacy unscoped entry."""
    config = load_play_config()
    return config.get(_key(game_id, scope)) or config.get(game_id)

def set_game_command(game_id: str, command: Optional[str], scope: Optional[str] = None) -> None:
    """Saves the chosen command for a game. None removes it, and any legacy unscoped entry."""
    config = load_play_config()

    if command is None:
        config.pop(_key(game_id, scope), None)
        config.pop(game_id, None)
    else:
        config[_key(game_id, scope)] = command

    save_play_config(config)

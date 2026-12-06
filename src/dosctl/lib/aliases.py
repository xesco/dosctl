"""Alias storage for game IDs.

Aliases are persisted to CONFIG_DIR/aliases.json and allow users to refer
to games by a memorable name instead of an 8-character hash ID. Each alias
records the collection it was made in; legacy entries without one match any.
"""

import json
import re
from typing import Dict, List, Optional

import click

from dosctl.config import CONFIG_DIR

ALIASES_FILE = CONFIG_DIR / "aliases.json"
_ALIAS_RE = re.compile(r"^[a-z0-9][a-z0-9\-]*$")


def _validate_alias(alias: str) -> None:
    """Raise ValueError if alias contains invalid characters."""
    if not _ALIAS_RE.match(alias):
        raise ValueError(
            f"Invalid alias '{alias}'. "
            "Aliases must start with a letter or digit and contain only "
            "lowercase letters, digits, and hyphens."
        )


def _load() -> Dict:
    if not ALIASES_FILE.exists():
        return {}
    try:
        with open(ALIASES_FILE) as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return {}


def _save(aliases: Dict) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    try:
        with open(ALIASES_FILE, "w") as f:
            json.dump(aliases, f, indent=2, sort_keys=True)
    except OSError as e:
        click.echo(f"Warning: Could not save aliases: {e}", err=True)


def _in_scope(entry: Dict, scope: Optional[str]) -> bool:
    """True when the alias belongs to collection scope (legacy aliases belong to every one)."""
    return scope is None or entry.get("collection") in (None, scope)


def set_alias(alias: str, game_id: str, game_name: str, scope: Optional[str] = None) -> None:
    """Create or update an alias pointing to game_id in collection scope, storing game_name."""
    _validate_alias(alias)
    aliases = _load()
    aliases[alias] = {"id": game_id, "name": game_name}
    if scope:
        aliases[alias]["collection"] = scope
    _save(aliases)


def remove_alias(alias: str) -> None:
    """Remove an alias. Raises KeyError if it does not exist."""
    aliases = _load()
    if alias not in aliases:
        raise KeyError(alias)
    del aliases[alias]
    _save(aliases)


def remove_aliases_for_game_id(game_id: str, scope: Optional[str] = None) -> List[str]:
    """Remove all aliases that point to the given game ID in collection scope."""
    aliases = _load()
    removed = [
        alias for alias, entry in aliases.items()
        if entry["id"] == game_id and _in_scope(entry, scope)
    ]

    if not removed:
        return []

    for alias in removed:
        del aliases[alias]

    _save(aliases)
    return sorted(removed)


def list_aliases() -> Dict[str, Dict[str, str]]:
    """Return all aliases as {alias: {"id": game_id, "name": game_name}}."""
    return _load()


def aliases_for_game_id(game_id: str, scope: Optional[str] = None) -> List[str]:
    """The aliases pointing to game_id in collection scope, sorted."""
    return sorted(
        alias for alias, entry in _load().items()
        if entry["id"] == game_id and _in_scope(entry, scope)
    )


def resolve_game_id(value: str, scope: Optional[str] = None) -> str:
    """Return the game ID for value.

    If value matches a known alias the associated game ID is returned.
    Otherwise value is returned unchanged, so raw 8-char IDs keep working.
    Raises click.ClickException for an alias made in another collection.
    """
    aliases = _load()
    entry = aliases.get(value)
    if entry is None:
        return value
    if not _in_scope(entry, scope):
        other = entry["collection"]
        raise click.ClickException(
            f"Alias '{value}' belongs to collection '{other}'. "
            f"Switch with 'dosctl col use {other}'."
        )
    return entry["id"]

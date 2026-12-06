"""Alias management commands."""

import click

from dosctl.lib.aliases import _validate_alias, list_aliases, remove_alias, set_alias
from dosctl.lib.decorators import ensure_cache


@click.group()
def alias():
    """Manage aliases for game IDs.

    Aliases let you refer to a game by a memorable name instead of its
    8-character ID:

      dosctl alias set doom 62ef2769

      dosctl play doom
    """


@alias.command(name="set")
@click.argument("alias_name")
@click.argument("game_id")
@ensure_cache
def alias_set(collection, alias_name, game_id):
    """Create or update ALIAS_NAME pointing to GAME_ID."""
    try:
        _validate_alias(alias_name)
    except ValueError as e:
        raise click.ClickException(str(e)) from e

    game = collection.find_game(game_id)
    if not game:
        raise click.ClickException(f"No game with ID '{game_id}' found in the collection.")

    set_alias(alias_name, game_id, game["name"], collection.scope)
    click.echo(f"Alias '{alias_name}' → '{game_id}' ({game['name']}) saved.")


@alias.command(name="remove")
@click.argument("alias_name")
def alias_remove(alias_name):
    """Remove ALIAS_NAME."""
    try:
        remove_alias(alias_name)
    except KeyError:
        raise click.ClickException(f"No alias '{alias_name}' found.") from None
    click.echo(f"Alias '{alias_name}' removed.")


@alias.command(name="list")
def alias_list():
    """List all defined aliases."""
    aliases = list_aliases()
    if not aliases:
        click.echo("No aliases defined. Use 'dosctl alias set' to create one.")
        return
    click.echo("Defined aliases:")
    for name, entry in sorted(aliases.items()):
        where = f" [{entry['collection']}]" if entry.get("collection") else ""
        click.echo(f"  {name} → {entry['id']} ({entry['name']}){where}")

"""Info command — show catalog metadata and local status for a game."""
import click

from dosctl.config import DOWNLOADS_DIR, INSTALLED_DIR
from dosctl.lib.aliases import aliases_for_game_id, resolve_game_id
from dosctl.lib.config_store import get_game_command
from dosctl.lib.decorators import ensure_cache


@click.command()
@click.argument("game_id", metavar="GAME_ID|ALIAS")
@ensure_cache
def info(collection, game_id):
    """Show information about a game."""
    scope = collection.scope
    game_id = resolve_game_id(game_id, scope)

    game = collection.find_game(game_id)
    if not game:
        raise click.ClickException(f"No game with ID '{game_id}' found in the collection.")

    aliases = aliases_for_game_id(game_id, scope)
    alias = aliases[0] if aliases else None

    # Determine status and relevant paths
    install_path = collection.installed_dir_for(INSTALLED_DIR) / game_id
    archive_path = collection.archive_path(game_id, collection.downloads_dir_for(DOWNLOADS_DIR))

    if install_path.exists():
        status = "Installed"
    elif archive_path.exists():
        status = "Downloaded"
    else:
        status = "Not downloaded"

    # Saved default executable
    command = get_game_command(game_id, scope)

    # Display
    click.echo(f"Name:    {game['name']}")
    click.echo(f"ID:      {game_id}")
    click.echo(f"Year:    {game.get('year') or '----'}")
    if alias:
        click.echo(f"Alias:   {alias}")
    click.echo(f"Status:  {status}")
    if status == "Downloaded":
        click.echo(f"Archive: {archive_path}")
    if status == "Installed":
        click.echo(f"Path:    {install_path}")
    if command:
        click.echo(f"Command: {command}")

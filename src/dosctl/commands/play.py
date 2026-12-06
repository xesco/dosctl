import click

from dosctl.lib.aliases import resolve_game_id
from dosctl.lib.config_store import get_game_command, set_game_command
from dosctl.lib.decorators import ensure_cache
from dosctl.lib.dosbox import DOSBOX_NOT_FOUND_HELP, get_dosbox_launcher, is_dosbox_installed
from dosctl.lib.executables import executable_exists, get_or_prompt_command
from dosctl.lib.game import INSTALL_ERRORS, install_game


@click.command()
@click.argument("game_id", metavar="GAME_ID|ALIAS")
@click.argument("command_parts", nargs=-1)
@click.option(
    "-c",
    "--configure",
    is_flag=True,
    default=False,
    help="Force re-selection of the default executable.",
)
@click.option(
    "-a",
    "--floppy",
    is_flag=True,
    default=False,
    help="Also mount game directory as A: drive and start there. Useful for floppy-based installers.",
)
@click.option(
    "-n",
    "--no-exec",
    is_flag=True,
    default=False,
    help="Open DOSBox with the game directory mounted but don't run anything. Useful for debugging.",
)
@ensure_cache
def play(collection, game_id, command_parts, configure, floppy, no_exec):
    """
    Plays a game. Prompts for an executable on the first run or when --configure is used.
    """
    scope = collection.scope
    game_id = resolve_game_id(game_id, scope)

    if not is_dosbox_installed():
        raise click.ClickException(DOSBOX_NOT_FOUND_HELP)

    if no_exec and (command_parts or configure):
        raise click.UsageError("--no-exec cannot be used with --configure or command arguments.")

    try:
        _, game_install_path = install_game(collection, game_id)
    except INSTALL_ERRORS as e:
        raise click.ClickException(str(e)) from e
    if not game_install_path:
        # The download already reported its error.
        raise click.exceptions.Exit(1)

    conf_path = game_install_path / "dosbox.conf"
    conf = conf_path if conf_path.exists() else None

    # No-exec mode: just mount the game directory and drop to DOS prompt
    if no_exec:
        _launch_game(game_install_path, floppy=floppy, conf=conf)
        return

    chosen_command_str = get_or_prompt_command(
        game_id, game_install_path, command_parts, configure, scope
    )
    if not chosen_command_str:
        raise click.exceptions.Exit(1)

    if floppy:
        _launch_game(game_install_path, chosen_command_str, floppy=True, conf=conf)
        return

    # Check before saving, so a mistyped command does not replace a working one.
    executable_name = chosen_command_str.split()[0]
    if not executable_exists(game_install_path, executable_name):
        if get_game_command(game_id, scope) == chosen_command_str:
            set_game_command(game_id, None, scope)
        raise click.ClickException(f"Executable '{executable_name}' not found.")

    set_game_command(game_id, chosen_command_str, scope)
    _launch_game(game_install_path, chosen_command_str, conf=conf)


def _launch_game(game_install_path, chosen_command_str=None, floppy=False, conf=None):
    """Launch the game with DOSBox.

    If chosen_command_str is None, opens DOSBox at the mounted directory
    without running any executable.
    """
    if chosen_command_str:
        click.echo(f"Starting '{chosen_command_str.upper()}' with DOSBox...")
    else:
        click.echo("Opening DOSBox at game directory...")

    try:
        get_dosbox_launcher().launch_game(
            game_path=game_install_path,
            command=chosen_command_str,
            exit_on_completion=True,
            floppy=floppy,
            conf=conf,
        )
    except RuntimeError as e:
        raise click.ClickException(
            f"{e}. Please ensure DOSBox is installed and available in your system PATH."
        ) from e
    except OSError as e:
        raise click.ClickException(f"Could not launch DOSBox: {e}") from e

"""Utilities for handling DOS game executables."""

from pathlib import Path
from typing import List, Optional

import click

from .config_store import get_game_command
from .platform import get_platform


def find_executables(game_path: Path) -> List[str]:
    """Find all executable files in a game directory."""
    platform = get_platform()
    extensions = platform.get_executable_extensions()

    executables = []

    # Use platform-specific extensions
    for ext in extensions:
        # Create case-insensitive patterns for each extension
        patterns = [
            f"**/*.{ext.lower()}",
            f"**/*.{ext.upper()}",
            f"**/*.{ext.capitalize()}",
        ]

        for pattern in patterns:
            executables.extend(
                [str(e.relative_to(game_path)) for e in game_path.glob(pattern)]
            )

    # Remove duplicates while preserving order
    seen = set()
    unique_executables = []
    for exe in executables:
        if exe.lower() not in seen:
            seen.add(exe.lower())
            unique_executables.append(exe)

    return sorted(unique_executables)


# The order DOS tries when a command has no extension.
_DOS_EXTENSIONS = (".com", ".exe", ".bat")


def _find_child(directory: Path, name: str) -> Optional[Path]:
    """The entry of directory named name, ignoring case as DOS does; an exact match wins."""
    try:
        matches = [p for p in directory.iterdir() if p.name.lower() == name.lower()]
    except OSError:
        return None
    return next((p for p in matches if p.name == name), matches[0] if matches else None)


def resolve_executable(game_path: Path, executable_name: str) -> Optional[Path]:
    """The file a DOS command runs: case-insensitive, with COM/EXE/BAT tried when no extension."""
    parts = [p for p in executable_name.replace("\\", "/").split("/") if p]
    if not parts:
        return None
    directory = game_path
    for part in parts[:-1]:
        directory = _find_child(directory, part)
        if directory is None or not directory.is_dir():
            return None

    name = parts[-1]
    candidates = [name]
    if Path(name).suffix.lower() not in _DOS_EXTENSIONS:
        candidates += [name + ext for ext in _DOS_EXTENSIONS]
    for candidate in candidates:
        found = _find_child(directory, candidate)
        if found is not None and found.is_file():
            return found
    return None


def executable_exists(game_path: Path, executable_name: str) -> bool:
    """Check if a DOS command's executable exists in the game directory."""
    return resolve_executable(game_path, executable_name) is not None


def get_or_prompt_command(game_id, game_install_path, command_parts, configure, scope=None):
    """Get the command to run, prompting if necessary.

    Resolves the executable to run for a game by checking (in order):
    1. --configure flag (forces re-selection)
    2. CLI-provided command parts
    3. Saved command from play_config.json
    4. Auto-detect and prompt user

    Shared by the play and net commands.
    """
    if configure:
        return prompt_for_executable(game_install_path, configure)

    # If user provides command on CLI, use it
    if command_parts:
        return " ".join(command_parts)

    # Check for saved command
    saved_command = get_game_command(game_id, scope)
    if saved_command:
        return saved_command

    # First run - prompt for executable
    click.echo(f"No default executable set for game '{game_id}'. Searching...")
    return prompt_for_executable(game_install_path, configure)


def prompt_for_executable(game_install_path, force_menu=False) -> Optional[str]:
    """Prompt user to select an executable.

    If only one executable is found and force_menu is False, auto-selects it.
    Otherwise shows a numbered menu for the user to choose from.
    """
    executables = find_executables(game_install_path)

    if not executables:
        click.echo(
            "Error: No executables (.exe, .com, .bat) found in the archive.", err=True
        )
        return None

    # If there's only one option and we're not forcing the menu, choose it automatically
    if len(executables) == 1 and not force_menu:
        click.echo(
            f"Found a single executable: '{executables[0]}'. Setting as default."
        )
        return executables[0]

    # Show menu for user selection
    while True:
        menu_items = [
            f"  {i}: {exe_name.upper()}" for i, exe_name in enumerate(executables, 1)
        ]
        click.echo("Please choose one of the following to run:")
        click.echo("\n".join(menu_items))

        choice = click.prompt("Select a file to execute", type=int)
        if 1 <= choice <= len(executables):
            return executables[choice - 1]
        else:
            click.echo("Invalid choice. Please try again.", err=True)

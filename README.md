# dosctl

[![PyPI](https://img.shields.io/pypi/v/dosctl)](https://pypi.org/project/dosctl/)
[![Python](https://img.shields.io/pypi/pyversions/dosctl)](https://pypi.org/project/dosctl/)
[![Release](https://img.shields.io/github/actions/workflow/status/xesco/dosctl/semantic-release.yml?label=release)](https://github.com/xesco/dosctl/actions/workflows/semantic-release.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**A command-line manager and launcher for DOS games via DOSBox.**

Type a game ID or alias and `dosctl` downloads, unpacks, and launches it in DOSBox — no archive hunting, manual unzipping, or mount scripts. Browse the built-in 20,000+ entry [Total DOS Collection Release 14](https://archive.org/details/Total_DOS_Collection_Release_14) catalog on the Internet Archive, or plug in your own local folders and S3-compatible buckets.

![dosctl Screenshot](dosctl-screenshot.png)

## Features

- **Zero-friction launching:** Automatically downloads, safely extracts (including legacy PKZIP Implode archives via `unzip`), mounts drive `C:`, and remembers your chosen executable per game.
- **Multiple game sources:** Uses Total DOS Collection Release 14 by default, plus custom **local directories** of `.zip` archives and public **S3-compatible buckets** (AWS S3, MinIO, Backblaze B2, DigitalOcean Spaces, Wasabi).
- **Memorable aliases:** Give any game a short name (`dosctl alias set tentacle 2c802b5e`) scoped to its collection.
- **Built-in IPX multiplayer:** Host or join DOSBox IPX games over LAN or the internet, complete with automatic UPnP port forwarding and shareable discovery codes like `DOOM-3KF8A`.
- **Power-user controls:** Floppy installer mode (`--floppy`), debug shell (`--no-exec`), per-game `dosbox.conf` overrides, and regex catalog search.
- **Cross-platform:** Supports Linux, macOS, and Windows (experimental).

## Installation

### Requirements

- **Python 3.8+**
- **DOSBox** (`dosbox-staging` is recommended and preferred automatically on Linux and macOS)
- **`unzip`** *(optional)* — needed only for early-1990s archives compressed with PKZIP Implode, which Python's `zipfile` module cannot read (pre-installed on macOS; available via your package manager on Linux)

### 1. Install DOSBox

```bash
# macOS (Homebrew)
brew install dosbox-staging   # Recommended (or: brew install dosbox)

# Ubuntu / Debian
sudo apt install dosbox
```

<details>
<summary>How <code>dosctl</code> locates DOSBox</summary>

`dosctl` uses the first binary it finds in this order:

| Platform | Lookup order |
|---|---|
| **Linux, macOS** | `dosbox-staging` on `PATH`, then `dosbox` on `PATH` |
| **Windows** | `dosbox.exe` or `dosbox` on `PATH`, then `C:\Program Files\DOSBox\dosbox.exe`, then `C:\Program Files (x86)\DOSBox\dosbox.exe` |

</details>

### 2. Install `dosctl`

```bash
# Recommended: isolated tool install
uv tool install dosctl
# or: pipx install dosctl

# Standard pip install
pip install dosctl
```

To install the latest development version directly from GitHub:

```bash
pip install git+https://github.com/xesco/dosctl.git
```

## Quick Start

Every game in a catalog has an 8-character ID shown in square brackets.

```bash
# 1. Search the catalog (downloads the catalog automatically on first run)
dosctl search "Day of the Tentacle"
```
```text
Found 4 game(s):
  [2c802b5e] (1993) Maniac Mansion- Day of the Tentacle v1.5 (1993)(LucasArts Entertainment Company LLC) [Adventure]
  ...
```

```bash
# 2. Play by ID — downloads, unpacks, prompts for an executable if there are several, and saves your choice
dosctl play 2c802b5e
```
```text
Please choose one of the following to run:
  1: DOTT.EXE
  2: TENTACLE.EXE
Select a file to execute: 2
Starting 'TENTACLE.EXE' with DOSBox...
```

```bash
# 3. Give it an alias so you never have to remember the ID
dosctl alias set tentacle 2c802b5e
dosctl play tentacle
```

## Collections

A **collection** is a catalog source `dosctl` reads games from. Only one collection is active at a time, and each collection gets its own scoped `downloads/<collection>/` and `installed/<collection>/` directories so IDs never collide.

| Type | Source format | Behavior |
|---|---|---|
| `tdc_release_14` | `https://...` (Internet Archive page) | Built-in `tdc` collection; caches catalog in `games.txt` and downloads archives on demand |
| `local_file` | `/path/to/zips` | Scans `.zip` files recursively on every run; unpacks in place (nothing copied to `downloads/`, `delete` never touches your source files) |
| `s3` | `s3://bucket[/prefix]` or `s3+https://host[:port]/bucket[/prefix]` | Anonymous `ListObjectsV2` over HTTP(S) for public AWS S3, MinIO, Backblaze B2, DigitalOcean Spaces, or Wasabi buckets |

### Managing collections

```bash
# Add a local folder of zip archives (type is auto-detected from the source)
dosctl col add mine ~/dos-games

# Or add an S3-compatible bucket
dosctl col add aws-mirror s3://my-bucket/dosgames
dosctl col add minio s3+https://minio.example.com:9000/games

# Switch to a collection and list all collections
dosctl col use mine
dosctl col list
```
```text
Collections:
  tdc         tdc_release_14  https://ia800906.us.archive.org/view_archive.php?archive=/4/items/Total_DOS_Collection_Release_14/TDC_Release_14.zip
* mine        local_file      /home/user/dos-games
  aws-mirror  s3              s3://my-bucket/dosgames
  minio       s3              s3+https://minio.example.com:9000/games
```

For local directories, `dosctl` treats every `.zip` file (at any depth) as a game: the filename without `.zip` becomes the name, the first four digits in parentheses become the year, and the first 8 characters of the SHA-1 hash of the relative path become the game ID.

### Temporary overrides with environment variables

Set these variables to use a collection for a single shell session without adding it (they take precedence over the active collection, and `dosctl col list` notes when an override is active):

| Variable | Value |
|---|---|
| `DOSCTL_COLLECTION` | Collection type: `local_file`, `tdc_release_14`, or `s3` |
| `DOSCTL_COLLECTION_SOURCE` | Local directory path, Internet Archive URL, or S3 bucket URI |

Want to implement another collection backend? See [src/dosctl/collections/README.md](src/dosctl/collections/README.md).

## Multiplayer (IPX Networking)

DOSBox emulates IPX over UDP so classic DOS multiplayer games work over a local network or across the internet. One player hosts the IPX server with `dosctl net host`, and everyone else connects with `dosctl net join`. Once inside the game, select IPX in the game's multiplayer menu. DOSBox stays open when the game exits so you can replay without reconnecting.

### LAN play

```bash
# Host
dosctl net host doom

# Other players on the same network (use the IP printed by the host)
dosctl net join doom 192.168.1.42
```

### Internet play

Pass `--internet` (`-i`) when hosting. `dosctl` will:

1. Ask your router via **UPnP** to forward the UDP port (default `19900`) and keep renewing the lease every 30 minutes until DOSBox exits, then remove the mapping cleanly.
2. Warn you if your router is behind **CGNAT** (common on Starlink and some ISPs), where port forwarding cannot work and another player should host.
3. Detect your public IP (via UPnP or `api.ipify.org` / `checkip.amazonaws.com`) and print a short **discovery code** (`WORD-NNNNN`, or `WORD-NNNNN-Pxxxx` for a custom port).

```bash
# Host over the internet (automatic UPnP + discovery code)
dosctl net host doom --internet

# Host when you already forwarded the port manually on your router
dosctl net host doom --internet --no-upnp --public-ip 203.0.113.5
```
```text
Setting up internet play (UPnP skipped)...
Using provided public IP: 203.0.113.5

Hosting IPX server on port 19900.
Your discovery code: NOON-00MBP

Share this code with other players. They can join with:
  dosctl net join doom NOON-00MBP

Starting 'DOOM.EXE' with DOSBox (IPX networking)...
```

```bash
# Join using the discovery code
dosctl net join doom NOON-00MBP
```

## Command Reference

Run `dosctl --help` or `dosctl <command> --help` at any time. Any command accepting `GAME_ID|ALIAS` works with either an 8-character ID or a saved alias.

| Command | Description |
|---|---|
| `dosctl list` | List all games in the active catalog (or only installed ones) |
| `dosctl search` | Search the catalog by regex and/or release year |
| `dosctl play` | Install (if needed) and launch a game in DOSBox |
| `dosctl info` | Show metadata, status, paths, alias, and saved launch command |
| `dosctl inspect` | List installed files or executables for a game |
| `dosctl delete` | Uninstall a game and clean up its archive, aliases, and saved command |
| `dosctl alias` | Manage memorable game aliases (`set`, `remove`, `list`) |
| `dosctl col` | Manage game collections (`add`, `use`, `list`, `remove`) |
| `dosctl net` | Host or join IPX multiplayer sessions (`host`, `join`) |
| `dosctl refresh` | Rebuild the active catalog from its source (`--force`) |
| `dosctl version` | Print the installed version (same as `dosctl -v`) |

### `dosctl list`

```bash
dosctl list                       # All games, sorted by name
dosctl list --sort-by year        # Sorted by release year
dosctl list --installed           # Only installed games
```

| Flag | Description |
|---|---|
| `-s, --sort-by [name\|year]` | Sort by `name` (default) or `year` |
| `-i, --installed` | Show only installed games |

### `dosctl search [QUERY]`

`QUERY` is a regular expression matched anywhere in the game name (case-insensitive by default). You must provide `QUERY`, `--year`, or both.

```bash
dosctl search "Dune" --sort-by year
dosctl search "^Dune II" --year 1992
dosctl search --year 1993
```

| Flag | Description |
|---|---|
| `-y, --year <year>` | Filter to games released in `<year>` |
| `-c, --case-sensitive` | Match case in `QUERY` |
| `-s, --sort-by [name\|year]` | Sort by `name` (default) or `year` |

### `dosctl play GAME_ID|ALIAS [COMMAND_PARTS]...`

Installs the game if needed, mounts its install directory as `C:`, runs the chosen command inside DOSBox, and exits DOSBox when the game closes.

Command resolution order:
1. `--configure` → prompts to pick from all executables in the install directory.
2. `COMMAND_PARTS` → runs the supplied command directly.
3. Saved default → runs the command saved from a previous launch.
4. Auto-detect → runs the sole executable if only one exists, otherwise prompts you to choose.

Before saving a command as the new default, `dosctl` checks that the executable exists (case-insensitively, automatically trying `.COM`, `.EXE`, and `.BAT` when the extension is omitted — so `doom` resolves to `DOOM.EXE`). Forward slashes are converted to backslashes, and paths inside subdirectories automatically `CD` into that folder first.

```bash
dosctl play tentacle                       # Run saved default command
dosctl play tentacle --configure           # Pick a different default executable
dosctl play tentacle DOTT.EXE              # Run DOTT.EXE and save it as default
dosctl play tentacle -- TENTACLE.EXE -x    # Use -- to pass flags starting with '-' to the game
dosctl play d44bf6dc INSTALL.EXE --floppy  # Mount as A: and C: for floppy-based installers
dosctl play tentacle --no-exec             # Drop into DOSBox at C:\> (or A:\> with -a)
```

| Flag | Description |
|---|---|
| `-c, --configure` | Prompt to re-select the default executable |
| `-a, --floppy` | Also mount the install directory as drive `A:` and start there (does not overwrite the saved default command) |
| `-n, --no-exec` | Open DOSBox at the prompt without running a command (cannot be combined with `--configure` or `COMMAND_PARTS`) |

**Per-game DOSBox configuration:** Place a `dosbox.conf` file inside a game's install directory (find it with `dosctl info <game>`) and `play`, `net host`, and `net join` will automatically pass it to DOSBox via `-conf` to customize CPU cycles, sound, or memory for that game alone.

### `dosctl info GAME_ID|ALIAS`

Displays catalog metadata, alias (if any), install status (`Not downloaded`, `Downloaded`, or `Installed`), relevant file path, and saved launch command.

```bash
dosctl info tentacle
```
```text
Name:    Maniac Mansion- Day of the Tentacle v1.5 (1993)(LucasArts Entertainment Company LLC) [Adventure]
ID:      2c802b5e
Year:    1993
Alias:   tentacle
Status:  Installed
Path:    ~/.local/share/dosctl/installed/tdc/2c802b5e
Command: TENTACLE.EXE
```

### `dosctl inspect GAME_ID|ALIAS`

Lists every file in an installed game's directory (recursively). Use `-e, --executables` to show only `.exe`, `.com`, and `.bat` files — handy right after running a floppy installer.

```bash
dosctl inspect -e tentacle
```

### `dosctl delete GAME_ID|ALIAS`

Prompts for confirmation, then removes the game's install directory, downloaded archive (for remote collections), scoped aliases, and saved default launch command.

```bash
dosctl delete tentacle
```

### `dosctl alias`

Aliases must start with a lowercase letter or digit and contain only lowercase letters, digits, and hyphens (`[a-z0-9][a-z0-9-]*`). Each alias is scoped to the collection active when it was created (legacy aliases without a collection match any collection).

| Subcommand | Description |
|---|---|
| `dosctl alias set <alias> <game-id>` | Create or update an alias for a game in the active collection |
| `dosctl alias remove <alias>` | Delete an alias |
| `dosctl alias list` | List all aliases with their game ID, name, and collection |

### `dosctl col`

Collection names follow the same `[a-z0-9][a-z0-9-]*` format as aliases.

| Subcommand | Description |
|---|---|
| `dosctl col add <name> <source> [-t, --type <type>]` | Register a collection (`local_file`, `tdc_release_14`, or `s3`) |
| `dosctl col use <name>` | Switch the active collection |
| `dosctl col list` | List all collections (`*` marks the active one) |
| `dosctl col remove <name>` | Remove a collection and its cached catalog (installed games are kept; built-in `tdc` cannot be removed) |

### `dosctl net`

| Subcommand | Flags |
|---|---|
| `dosctl net host GAME_ID\|ALIAS [COMMAND_PARTS]...` | `-p/--port` (default `19900`), `-c/--configure`, `-i/--internet`, `-I/--public-ip` (requires `-i`), `-U/--no-upnp` (requires `-i`), `-n/--no-exec` |
| `dosctl net join GAME_ID\|ALIAS HOST_IP [COMMAND_PARTS]...` | `-p/--port` (default `19900`; overridden if a discovery code carries a custom port), `-c/--configure` |

### `dosctl refresh --force`

Rebuilds the active collection's catalog from its source. Without `--force`, prints a reminder and makes no changes.

### `dosctl version`

Prints the installed version (`dosctl 2.0.1`). Equivalent to `dosctl -v` / `dosctl --version`.

## Files & Storage

`dosctl` stores configuration and game data in platform-standard locations (unified into a single directory on macOS and Windows):

| Platform | Config directory | Data directory |
|---|---|---|
| **Linux** | `~/.config/dosctl/` | `~/.local/share/dosctl/` |
| **macOS** | `~/.local/share/dosctl/` | `~/.local/share/dosctl/` |
| **Windows** | `%USERPROFILE%\AppData\Local\dosctl\` | `%USERPROFILE%\AppData\Local\dosctl\` |

```text
<config-dir>/
├── aliases.json                       # Game aliases (per collection)
├── collections.json                   # Registered collections and active selection
├── play_config.json                   # Saved default launch commands (per collection)
└── ipx.conf                           # Generated DOSBox config enabling IPX networking

<data-dir>/
├── collections/
│   ├── games.txt                      # Built-in 'tdc' catalog
│   └── <collection>/games.txt         # Cached catalog for other remote collections
├── downloads/<collection>/            # Downloaded archives: '<name> [<game-id>].zip'
└── installed/<collection>/<game-id>/  # Unpacked game files (optional dosbox.conf)
```

> **Upgrading from `dosctl` 1.x:** Version 2.0 scopes `installed/` and `downloads/` per collection (`installed/tdc/<game-id>/` instead of `installed/<game-id>/`) and does not migrate old flat directories automatically. Either move them into place manually (`mv installed/<game-id> installed/tdc/<game-id>`, and the same for `downloads/`) or simply re-run `dosctl play` and delete the leftover flat directories.

## Development

`dosctl` uses [uv](https://docs.astral.sh/uv/) for environment and dependency management.

```bash
git clone https://github.com/xesco/dosctl.git
cd dosctl
uv sync                # Create .venv and install runtime + dev dependencies
uv run dosctl --help   # Run the CLI from source
uv run pytest          # Run the test suite
uv run ruff check .    # Lint
```

Contributions are welcome! Commits follow [Conventional Commits](https://www.conventionalcommits.org/) and releases publish automatically on pushes to `main`. See [CONTRIBUTING.md](CONTRIBUTING.md) for details.

## Disclaimer & License

`dosctl` does not host or distribute any games. It is a management interface for external archives and local files, and you are solely responsible for ensuring you have the legal rights to any content you use.

Released under the [MIT License](LICENSE).

# AGENTS.md

Guidance for AI coding agents working in this repository.

## Project Overview

dosctl is a Python CLI tool for managing and playing DOS games via DOSBox. It supports game collections from Archive.org (built-in Total DOS Collection Release 14), local directories of zip archives, and S3-compatible buckets, manages installations, and launches games through DOSBox (including IPX multiplayer). Supports Linux, macOS, and Windows.

## Development Commands

This project uses [uv](https://docs.astral.sh/uv/). The interpreter is pinned in
`.python-version`; dev dependencies live in `[dependency-groups]` and install by
default with `uv sync`.

```bash
# Create .venv and install runtime + dev dependencies
uv sync

# Run all tests
uv run pytest

# Run a single test file
uv run pytest tests/test_config.py

# Run a specific test
uv run pytest tests/test_config.py::test_function_name

# Build package
uv build

# Lint (ruff config lives in pyproject.toml)
uv run ruff check .
uv run ruff check --fix .
```

## Architecture

### CLI Layer (Click framework)
- **Entry point:** `src/dosctl/main.py` — defines the `cli` Click group with subcommands: list, search, play, inspect, delete, refresh, net, alias, col, info, version
- **Commands:** `src/dosctl/commands/` — each file is one subcommand (net.py, alias.py and col.py are Click subgroups)

### Net Command (`src/dosctl/commands/net.py`)
- Click subgroup with two subcommands: `host` and `join`
- `host` — starts DOSBox as IPX server. LAN mode by default; `--internet/-i` enables UPnP port mapping, public IP detection, and discovery code generation. Additional flags: `--public-ip/-I` (skip IP detection), `--no-upnp/-U` (skip UPnP), `--port/-p`, `--configure/-c`, `--no-exec/-n` (DOSBox prompt only)
- `join` — connects to an IPX server. Accepts raw IP (LAN) or discovery code (internet). Uses `resolve_host()` to auto-detect format. Flags: `--port/-p`, `--configure/-c`
- `_setup_internet_hosting()` orchestrates UPnP → CGNAT detection → public IP → discovery code display
- `launch_game()` returns the DOSBox `Popen` without waiting; when a UPnP mapping is active, `host` waits on it via `_hold_port_mapping()` (renewing the lease every 30 min), because the mapper's atexit cleanup closes the port as soon as dosctl exits
- `_prepare_game()` and `_launch_net_game()` are shared helpers for game installation and DOSBox launch

### Core Pattern: `@ensure_cache` decorator (`src/dosctl/lib/decorators.py`)
Most commands are wrapped with `@ensure_cache`, which automatically creates directories, initializes the game collection, and loads/downloads the game cache before passing the collection to the command handler. This is the central orchestration mechanism.

### Collection Backend (`src/dosctl/collections/`)
- `base.py` — `BaseCollection` ABC defining the collection interface; `CatalogCollection` with the shared in-memory list, ID lookup, `archive_path()` (downloads are `<name> [<id>].zip`) and safe unzip; `RemoteCatalogCollection` with the `games.txt` catalog and the `.part`-then-rename download shared by Archive.org and S3
- `archive_org.py` — `ArchiveOrgCollection` base + `TotalDOSCollectionRelease14` concrete class
- `s3.py` — `S3Collection`: anonymous ListObjectsV2 over HTTPS for `s3://` and `s3+http(s)://` sources
- `local_file.py` — `LocalFileCollection`: zip archives in a local directory, rescanned every run, unpacked in place
- `factory.py` — creates collection instances; keys `tdc_release_14`, `local_file`, and `s3`
- The collection in use comes from `lib/collections_store.py`: `DOSCTL_COLLECTION`/`DOSCTL_COLLECTION_SOURCE` if set, else the active entry of `collections.json` (built-in `tdc` by default); each named collection has its own cache dir
- Game IDs are 8-character SHA1 hash prefixes derived from the archive path

### Platform Abstraction (`src/dosctl/lib/platform.py`)
- `PlatformBase` ABC for OS-specific paths and DOSBox detection
- `UnixPlatform`, `MacOSPlatform`, `WindowsPlatform` implementations
- `PlatformFactory` and `get_platform()` singleton

### DOSBox Launcher (`src/dosctl/lib/dosbox.py`)
- `DOSBoxLauncher` ABC and `StandardDOSBoxLauncher` using subprocess.Popen
- `get_dosbox_launcher()` singleton factory, `is_dosbox_available()`, `is_dosbox_installed()`
- Supports IPX networking via the `ipx` option (accepts `IPXServerConfig` or `IPXClientConfig`), which injects `-conf ipx.conf` and `IPXNET` commands

### IPX Networking (`src/dosctl/lib/network.py`)
- `IPXServerConfig` / `IPXClientConfig` dataclasses with `to_dosbox_command()` methods
- `get_local_ip()` helper for LAN IP detection
- `get_public_ip()` helper for public IP detection via external services
- `is_cgnat_address()` helper to detect CGNAT/private WAN IPs (Starlink, etc.)

### Discovery Codes (`src/dosctl/lib/discovery.py`)
- Encodes IPv4 + port into human-friendly codes like `DOOM-3KF8A`
- 256-word list maps first IP byte to a word; remaining 3 bytes as base36
- `encode_discovery_code()`, `decode_discovery_code()`, `resolve_host()` (auto-detects raw IP vs code)
- Word list stored in `src/dosctl/lib/wordlist.txt` (8 words per line)

### UPnP Port Mapping (`src/dosctl/lib/upnp.py`)
- Stdlib-only UPnP IGD implementation for automatic router port forwarding
- SSDP discovery, SOAP port mapping, external IP retrieval
- `UPnPPortMapper` class with atexit cleanup of registered mappings

### Alias Command (`src/dosctl/commands/alias.py`)
- Click subgroup with three subcommands: `set`, `remove`, `list`
- `set ALIAS_NAME GAME_ID` — creates/updates an alias; validates format (lowercase letters, digits, hyphens) and that the game exists
- `remove ALIAS_NAME` — deletes an alias
- `list` — shows all aliases with their game IDs and names

### Col Command (`src/dosctl/commands/col.py`)
- Click subgroup with four subcommands: `add`, `use`, `list`, `remove`
- `add NAME SOURCE [--type]` — type defaults to `tdc_release_14` for `http(s)://`, `s3` for `s3://` or `s3+http(s)://`, and `local_file` otherwise; a local directory must exist and is stored resolved
- `use NAME` — sets the active collection; `list` marks it with `*` and notes an env override; `remove` deletes the entry and its cache dir, refuses `tdc`, and falls back to `tdc` when the active one is removed

### Info Command (`src/dosctl/commands/info.py`)
- `dosctl info GAME_ID|ALIAS` — shows game metadata (name, ID, year, alias if set, status)
- Status: "Not downloaded", "Downloaded", or "Installed"; shows archive/install path and saved default command

### Other Key Modules
- `config.py` — platform-aware directory paths (config, data, collections, downloads, installed); also defines `IPX_CONF_PATH` and `TDC_RELEASE_14_SOURCE`
- `lib/game.py` — game download, extraction, and installation
- `lib/aliases.py` — alias storage in `aliases.json`; each alias records its `collection` (legacy entries without one match any); `set_alias()`, `remove_alias()`, `remove_aliases_for_game_id()`, `aliases_for_game_id()`, `list_aliases()`, `resolve_game_id()` (resolves alias or passes through raw game ID; raises `ClickException` for another collection's alias). Pass `collection.scope` to all of them
- `lib/collections_store.py` — named collections in `collections.json`; `add_collection()`, `set_active()`, `remove_collection()`, `list_collections()`, `resolve_collection()`
- `lib/config_store.py` — persists chosen executable/command per game in `play_config.json`, keyed `<collection>:<game_id>` with a fallback to legacy bare-ID keys (migrated from old `run_config.json`)
- `lib/executables.py` — finds .exe/.com/.bat files in game directories; `resolve_executable()` matches a DOS command case-insensitively and tries COM/EXE/BAT when the extension is omitted; shared executable selection/prompting logic used by both play and net commands
- `lib/display.py` — terminal display formatting for game listings

## Conventions

- **Commits:** Conventional Commits format. `feat:` = minor bump, `fix:` = patch bump, `chore:` = no bump. See CONTRIBUTING.md.
- **Releases:** Automated via semantic-release on push to `main`. Updates version in both `pyproject.toml` and `src/dosctl/__init__.py`.
- **Python:** Requires >=3.8. Dependencies: click, requests, tqdm.
- **Testing:** pytest with unittest.mock. Tests use temporary directories for isolation.
- **Linting:** ruff (config in `pyproject.toml`): rules `E/F/W/I/B/UP`, `target-version = py38`, `line-length = 100` (E501 ignored).
- **Errors:** commands raise `click.ClickException` (exit 1) or `click.UsageError` (exit 2) instead of printing and returning; library code raises plain exceptions (`INSTALL_ERRORS` in `lib/game.py` lists what `install_game` raises).
- **Patterns:** Factory pattern for platform/collection/launcher. ABC for extensibility. Singletons for platform and launcher instances.

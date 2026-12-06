"""Multiplayer networking commands for DOS games via IPX."""

import subprocess

import click

from dosctl.lib.aliases import resolve_game_id
from dosctl.lib.config_store import get_game_command, set_game_command
from dosctl.lib.decorators import ensure_cache
from dosctl.lib.discovery import encode_discovery_code, resolve_host
from dosctl.lib.dosbox import DOSBOX_NOT_FOUND_HELP, get_dosbox_launcher, is_dosbox_installed
from dosctl.lib.executables import executable_exists, get_or_prompt_command
from dosctl.lib.game import INSTALL_ERRORS, install_game
from dosctl.lib.network import (
    DEFAULT_IPX_PORT,
    IPXClientConfig,
    IPXServerConfig,
    get_local_ip,
    get_public_ip,
    is_cgnat_address,
)
from dosctl.lib.upnp import UPnPPortMapper

# Renew the UPnP lease (3600 s) well before it runs out.
_LEASE_RENEW_SECONDS = 1800


def _check_dosbox():
    """Raise a ClickException with install help when DOSBox is missing."""
    if not is_dosbox_installed():
        raise click.ClickException(DOSBOX_NOT_FOUND_HELP)


def _install(collection, game_id):
    """Install the game and return its path; raises ClickException or Exit on failure."""
    try:
        _, game_install_path = install_game(collection, game_id)
    except INSTALL_ERRORS as e:
        raise click.ClickException(str(e)) from e
    if not game_install_path:
        # The download already reported its error.
        raise click.exceptions.Exit(1)
    return game_install_path


def _prepare_game(collection, game_id, command_parts, configure):
    """Install game and resolve executable. Returns (install_path, command)."""
    scope = collection.scope
    game_install_path = _install(collection, game_id)

    chosen_command_str = get_or_prompt_command(
        game_id, game_install_path, command_parts, configure, scope
    )
    if not chosen_command_str:
        raise click.exceptions.Exit(1)

    # Check before saving, so a mistyped command does not replace a working one.
    executable_name = chosen_command_str.split()[0]
    if not executable_exists(game_install_path, executable_name):
        if get_game_command(game_id, scope) == chosen_command_str:
            set_game_command(game_id, None, scope)
        raise click.ClickException(f"Executable '{executable_name}' not found.")

    set_game_command(game_id, chosen_command_str, scope)
    return game_install_path, chosen_command_str


def _launch_net_game(game_install_path, chosen_command_str, ipx_config, conf=None):
    """Launch a game with DOSBox and IPX networking enabled; returns the DOSBox process.

    If chosen_command_str is None, opens DOSBox at the mounted directory
    with IPX networking but without running any executable.
    """
    if chosen_command_str:
        click.echo(
            f"Starting '{chosen_command_str.upper()}' with DOSBox (IPX networking)..."
        )
    else:
        click.echo("Opening DOSBox at game directory (IPX networking)...")

    try:
        return get_dosbox_launcher().launch_game(
            game_path=game_install_path,
            command=chosen_command_str,
            ipx=ipx_config,
            conf=conf,
        )
    except RuntimeError as e:
        raise click.ClickException(
            f"{e}. Please ensure DOSBox is installed and available in your system PATH."
        ) from e
    except OSError as e:
        raise click.ClickException(f"Could not launch DOSBox: {e}") from e


def _hold_port_mapping(process, mapper, port):
    """Wait for DOSBox to exit, renewing the UPnP lease; the atexit cleanup then closes the port."""
    click.echo(f"Keeping UDP port {port} open until DOSBox exits.")
    local_ip = get_local_ip()
    try:
        while True:
            try:
                process.wait(timeout=_LEASE_RENEW_SECONDS)
                return
            except subprocess.TimeoutExpired:
                if local_ip:
                    mapper.add_port_mapping(port, local_ip)
    except KeyboardInterrupt:
        click.echo("\nInterrupted; closing the port.")


def _setup_internet_hosting(port, game_id, public_ip=None, no_upnp=False):
    """Set up internet hosting: UPnP port mapping + public IP + discovery code.

    Args:
        port: UDP port for the IPX server.
        game_id: Game ID (used in the join hint message).
        public_ip: If provided, skip public IP detection and use this IP.
        no_upnp: If True, skip UPnP port mapping entirely.

    Returns:
        UPnPPortMapper instance (or None) for cleanup registration.
    """
    local_ip = get_local_ip()
    mapper = None

    # Step 1: Attempt UPnP port mapping (unless bypassed)
    if no_upnp:
        click.echo("Setting up internet play (UPnP skipped)...")
    else:
        click.echo("Setting up internet play...")
        try:
            mapper = UPnPPortMapper()
            if mapper.discover_gateway():
                if local_ip and mapper.add_port_mapping(port, local_ip):
                    mapper.register_cleanup()
                    if mapper.verify_port_mapping(port):
                        click.echo(
                            f"UPnP: Port mapping added and verified (UDP port {port})."
                        )
                    else:
                        click.echo(
                            f"UPnP: Port mapping added but could not verify "
                            f"(UDP port {port}). It may still work.",
                        )
                else:
                    # Probe for CGNAT: check the router's WAN IP
                    wan_ip = mapper.get_external_ip()
                    if not wan_ip or is_cgnat_address(wan_ip):
                        click.echo(
                            "UPnP: Port mapping failed. Your router appears "
                            "to be behind CGNAT (common with Starlink and "
                            "some ISPs), so port forwarding won't work.\n"
                            "The easiest option is to ask the other player "
                            "to host instead. Alternatively, get a public IP "
                            "from your ISP or use a VPN.",
                            err=True,
                        )
                    else:
                        detail = ""
                        if mapper._last_error:
                            detail = f" ({mapper._last_error})"
                        click.echo(
                            f"UPnP: Could not open port automatically{detail}. "
                            f"If you have already forwarded UDP port {port} to "
                            f"{local_ip or 'your machine'}, you can ignore this. "
                            f"Otherwise, manually forward the port on your "
                            f"router.",
                            err=True,
                        )
                    mapper = None
            else:
                click.echo(
                    f"UPnP: No gateway found. If you have already forwarded "
                    f"UDP port {port}, you can ignore this. If you're on a "
                    f"mobile hotspot, ask the other player to host instead.",
                    err=True,
                )
                mapper = None
        except Exception:
            click.echo(
                f"UPnP: Could not open port automatically. If you have "
                f"already forwarded UDP port {port} to "
                f"{local_ip or 'your machine'}, you can ignore this. "
                f"Otherwise, manually forward the port on your router.",
                err=True,
            )
            mapper = None

    # Step 2: Detect public IP (use provided IP, or try UPnP, then external service)
    if public_ip:
        click.echo(f"Using provided public IP: {public_ip}")
    else:
        if mapper:
            public_ip = mapper.get_external_ip()
        if not public_ip:
            click.echo("Detecting public IP address...")
            public_ip = get_public_ip()

    # Step 3: Generate and display discovery code
    if public_ip:
        code = encode_discovery_code(public_ip, port)
        click.echo(f"\nHosting IPX server on port {port}.")
        click.echo(f"Your discovery code: {code}")
        click.echo(
            f"\nShare this code with other players. They can join with:"
            f"\n  dosctl net join {game_id} {code}"
        )
    else:
        click.echo(
            "\nCould not detect your public IP address.",
            err=True,
        )
        click.echo(f"Hosting IPX server on port {port}.")
        if local_ip:
            click.echo(f"Your local IP appears to be: {local_ip}")
        click.echo(
            "Share your public IP address with the other player so they can join.",
        )

    click.echo()
    return mapper


@click.group(invoke_without_command=True)
@click.pass_context
def net(ctx):
    """Multiplayer networking commands (IPX over LAN or internet)."""
    if ctx.invoked_subcommand is None:
        click.echo(ctx.get_help())


@net.command()
@click.argument("game_id", metavar="GAME_ID|ALIAS")
@click.argument("command_parts", nargs=-1)
@click.option(
    "-p",
    "--port",
    default=DEFAULT_IPX_PORT,
    type=int,
    show_default=True,
    help="UDP port for the IPX server.",
)
@click.option(
    "-c",
    "--configure",
    is_flag=True,
    default=False,
    help="Force re-selection of the default executable.",
)
@click.option(
    "-i",
    "--internet",
    is_flag=True,
    default=False,
    help="Enable internet play (UPnP port mapping + discovery code).",
)
@click.option(
    "-I",
    "--public-ip",
    default=None,
    type=str,
    help="Specify your public IP address (skips automatic detection).",
)
@click.option(
    "-U",
    "--no-upnp",
    is_flag=True,
    default=False,
    help="Skip UPnP port mapping (use if port is already forwarded).",
)
@click.option(
    "-n",
    "--no-exec",
    is_flag=True,
    default=False,
    help="Open DOSBox with the game directory mounted but don't run anything. Useful for debugging.",
)
@ensure_cache
def host(
    collection,
    game_id,
    command_parts,
    port,
    configure,
    internet,
    public_ip,
    no_upnp,
    no_exec,
):
    """Host a multiplayer game as an IPX server.

    Starts DOSBox with an IPX server so other players can connect.

    For LAN play, share your IP address with them:

      dosctl net join GAME_ID YOUR_IP

    For internet play, use the --internet flag to get a discovery code:

      dosctl net host GAME_ID --internet

    If you have already configured port forwarding on your router, you can
    skip UPnP and/or specify your public IP directly:

      dosctl net host GAME_ID --internet --no-upnp --public-ip 203.0.113.5
    """
    _check_dosbox()

    game_id = resolve_game_id(game_id, collection.scope)

    if (public_ip or no_upnp) and not internet:
        raise click.UsageError("--public-ip and --no-upnp require the --internet flag.")

    if no_exec and (command_parts or configure):
        raise click.UsageError("--no-exec cannot be used with --configure or command arguments.")

    if no_exec:
        game_install_path, chosen_command_str = _install(collection, game_id), None
    else:
        game_install_path, chosen_command_str = _prepare_game(
            collection, game_id, command_parts, configure
        )

    mapper = None
    if internet:
        mapper = _setup_internet_hosting(port, game_id, public_ip=public_ip, no_upnp=no_upnp)
    else:
        # LAN mode: show local IP and join instructions
        local_ip = get_local_ip()
        click.echo(f"\nHosting IPX server on port {port}.")
        if local_ip:
            click.echo(f"Your local IP appears to be: {local_ip}")
            click.echo(
                f"\nOther players on your network can join with:"
                f"\n  dosctl net join {game_id} {local_ip}"
            )
            if port != DEFAULT_IPX_PORT:
                click.echo(f"  dosctl net join {game_id} {local_ip} --port {port}")
        else:
            click.echo(
                "Could not detect your local IP. "
                "Share your IP address with the other player."
            )
        click.echo()

    ipx_config = IPXServerConfig(port=port)
    conf_path = game_install_path / "dosbox.conf"
    process = _launch_net_game(
        game_install_path, chosen_command_str, ipx_config,
        conf=conf_path if conf_path.exists() else None,
    )

    # dosctl must outlive DOSBox: exiting runs the atexit cleanup that closes the port.
    if mapper is not None and process is not None:
        _hold_port_mapping(process, mapper, port)


@net.command()
@click.argument("game_id", metavar="GAME_ID|ALIAS")
@click.argument("host_ip")
@click.argument("command_parts", nargs=-1)
@click.option(
    "-p",
    "--port",
    default=DEFAULT_IPX_PORT,
    type=int,
    show_default=True,
    help="UDP port of the IPX server.",
)
@click.option(
    "-c",
    "--configure",
    is_flag=True,
    default=False,
    help="Force re-selection of the default executable.",
)
@ensure_cache
def join(collection, game_id, host_ip, command_parts, port, configure):
    """Join a multiplayer game as an IPX client.

    Connects to a DOSBox IPX server hosted by another player. You can use
    either an IP address or a discovery code:

      dosctl net join GAME_ID 192.168.1.42        # LAN (raw IP)

      dosctl net join GAME_ID DOOM-3KF8A          # Internet (discovery code)
    """
    _check_dosbox()

    game_id = resolve_game_id(game_id, collection.scope)

    # Resolve host_ip: could be a raw IP or a discovery code
    try:
        resolved_ip, resolved_port = resolve_host(host_ip, default_port=port)
    except ValueError as e:
        raise click.BadParameter(str(e), param_hint="HOST_IP") from e

    # A discovery code's embedded custom port wins over --port; a raw IP uses --port.
    if "." not in host_ip and resolved_port != DEFAULT_IPX_PORT:
        actual_port = resolved_port
    else:
        actual_port = port

    game_install_path, chosen_command_str = _prepare_game(
        collection, game_id, command_parts, configure
    )

    if "." not in host_ip:
        click.echo(f"\nResolved discovery code: {resolved_ip}:{actual_port}")

    click.echo(f"Connecting to IPX server at {resolved_ip}:{actual_port}...")
    click.echo()

    ipx_config = IPXClientConfig(host=resolved_ip, port=actual_port)
    conf_path = game_install_path / "dosbox.conf"
    _launch_net_game(
        game_install_path, chosen_command_str, ipx_config,
        conf=conf_path if conf_path.exists() else None,
    )

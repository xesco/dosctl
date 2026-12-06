import hashlib
import os
import re
import shutil
import subprocess
import tempfile
import zipfile
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Dict, List, Optional

import click
import requests
from tqdm import tqdm

# Compression methods zipfile can read: stored, deflate, bzip2 and lzma.
_PYTHON_ZIP_METHODS = {
    zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED, zipfile.ZIP_BZIP2, zipfile.ZIP_LZMA,
}


class BaseCollection(ABC):
    """
    Abstract base class for a game collection.
    """
    def __init__(self, source: str):
        self.source = source
        # Name of the subdirectory of downloads/ and installed/ that holds this
        # collection's games; None is only used by tests and direct construction.
        self.scope = None

    def installed_dir_for(self, base: Path) -> Path:
        """The directory where this collection's installed games live under base."""
        return base / self.scope if self.scope else base

    def downloads_dir_for(self, base: Path) -> Path:
        """The directory where this collection's downloaded archives live under base."""
        return base / self.scope if self.scope else base

    @abstractmethod
    def load(self) -> None:
        pass

    @abstractmethod
    def get_games(self) -> List[Dict]:
        pass

    @abstractmethod
    def download_game(self, game_name: str, destination: str) -> None:
        pass


class CatalogCollection(BaseCollection):
    """
    A collection of zip archives held in an in-memory list.
    Subclasses build the list and fetch archives; lookup and unpacking live here.
    """

    def __init__(self, source: str, cache_dir: str, collection_name: str):
        super().__init__(source)
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.collection_name = collection_name
        self._games_data: List[Dict] = []
        self._games_index: Dict[str, Dict] = {}

    @abstractmethod
    def ensure_cache_is_present(self, force_refresh: bool = False) -> None:
        """Makes the list of games available."""

    @abstractmethod
    def _populate_games_data(self) -> None:
        """Fills _games_data."""

    def load(self, force_refresh: bool = False) -> None:
        self.ensure_cache_is_present(force_refresh=force_refresh)
        self._populate_games_data()

    def _parse_filename(self, filename: str) -> Dict:
        """
        Parses a filename to extract the year and a clean name.
        Can be overridden by subclasses for different parsing logic.
        """
        name_part = re.sub(r'\.zip$', '', filename, flags=re.IGNORECASE)
        year = None

        # Try to find a year like (1995) in the name
        match = re.search(r'\(([0-9]{4})\)', name_part)
        if match:
            year = match.group(1)

        return {"name": name_part, "year": year}

    def get_games(self) -> List[Dict]:
        if not self._games_data:
            self._populate_games_data()
        return self._games_data

    def _ensure_index(self) -> None:
        """(Re)build the id->game index when it is out of sync with _games_data."""
        if len(self._games_index) != len(self._games_data):
            self._games_index = {game["id"]: game for game in self._games_data}

    def find_game(self, game_id: str) -> Optional[Dict]:
        if not self._games_data:
            self._populate_games_data()
        self._ensure_index()
        return self._games_index.get(game_id)

    def archive_path(self, game_id: str, downloads_dir: Path) -> Path:
        """Where the game's downloaded archive lives: '<name> [<id>].zip', unique per game.

        A legacy '<name>.zip' from older versions is still used when no other game shares the name.
        """
        game = self.find_game(game_id)
        if not game:
            raise FileNotFoundError(f"Game with ID '{game_id}' not found.")
        path = Path(downloads_dir) / f"{game['name']} [{game_id}].zip"
        legacy = Path(downloads_dir) / f"{game['name']}.zip"
        if not path.exists() and legacy.exists():
            if sum(1 for g in self._games_data if g["name"] == game["name"]) == 1:
                return legacy
        return path

    def unzip_game(self, game_id: str, download_path: Path, install_path: Path) -> None:
        """
        Unzips a downloaded game to a specified installation directory.
        """
        zip_filepath = self.archive_path(game_id, download_path)

        if not zip_filepath.exists():
            raise FileNotFoundError(f"Downloaded game zip not found at '{zip_filepath}'")

        self._unpack_archive(zip_filepath, install_path)

    def _unpack_archive(self, zip_filepath: Path, install_path: Path) -> None:
        click.echo(f"Unzipping '{zip_filepath.name}' to '{install_path}'...")
        with zipfile.ZipFile(zip_filepath, 'r') as zip_ref:
            self._extract_zip_safely(zip_ref, install_path)
        click.echo("Unzip complete.")

    def _extract_zip_safely(self, zip_ref: zipfile.ZipFile, install_path: Path) -> None:
        """Extract a ZIP into the install path without allowing path escapes.

        Files are extracted into a sibling temporary directory first and only
        moved into place after the whole archive has been validated and
        extracted successfully.
        """
        install_parent = install_path.parent
        install_parent.mkdir(parents=True, exist_ok=True)

        temp_install_path = Path(
            tempfile.mkdtemp(prefix=f"{install_path.name}.tmp-", dir=str(install_parent))
        )

        try:
            members = zip_ref.infolist()
            targets = [
                self._validated_extract_path(m.filename, install_root=temp_install_path)
                for m in members
            ]

            if self._needs_external_unzip(members):
                self._extract_with_unzip(Path(zip_ref.filename), temp_install_path)
            else:
                self._extract_members(zip_ref, members, targets)

            temp_install_path.rename(install_path)
        except Exception:
            shutil.rmtree(temp_install_path, ignore_errors=True)
            raise

    def _extract_members(self, zip_ref: zipfile.ZipFile, members, targets) -> None:
        for member, target_path in zip(members, targets):
            if member.is_dir():
                target_path.mkdir(parents=True, exist_ok=True)
                continue

            target_path.parent.mkdir(parents=True, exist_ok=True)
            with zip_ref.open(member, "r") as source, open(target_path, "wb") as dest:
                shutil.copyfileobj(source, dest)

    def _needs_external_unzip(self, members) -> bool:
        """True when a member uses a method zipfile cannot read, e.g. PKZIP 1.x Implode."""
        return any(m.compress_type not in _PYTHON_ZIP_METHODS for m in members)

    def _extract_with_unzip(self, zip_filepath: Path, target_dir: Path) -> None:
        unzip = shutil.which("unzip")
        if not unzip:
            raise RuntimeError(
                f"'{zip_filepath.name}' uses a compression method Python cannot read "
                "and the 'unzip' command is not installed."
            )
        result = subprocess.run(
            [unzip, "-qq", "-o", str(zip_filepath), "-d", str(target_dir)],
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
        )
        # Info-ZIP exits 1 for warnings after a complete extraction.
        if result.returncode > 1:
            raise RuntimeError(f"unzip failed on '{zip_filepath.name}': {result.stderr.strip()}")

    def _validated_extract_path(self, member_name: str, install_root: Path) -> Path:
        """Return the validated extraction target for a ZIP member."""
        normalized_name = member_name.replace("\\", "/")

        if not normalized_name or normalized_name.startswith("/"):
            raise ValueError(f"Archive contains an unsafe path: '{member_name}'")

        if re.match(r"^[A-Za-z]:", normalized_name):
            raise ValueError(f"Archive contains an unsafe path: '{member_name}'")

        member_path = Path(normalized_name)
        if any(part in ("", ".", "..") for part in member_path.parts):
            raise ValueError(f"Archive contains an unsafe path: '{member_name}'")

        return install_root.joinpath(*member_path.parts)


class RemoteCatalogCollection(CatalogCollection):
    """
    A catalog fetched over HTTP: the game list is cached in games.txt and
    archives are downloaded into the downloads directory.
    Subclasses fetch the list and build download URLs.
    """

    REQUEST_HEADERS = {"User-Agent": "Mozilla/5.0"}

    @property
    def cache_file(self) -> Path:
        return self.cache_dir / "games.txt"

    @abstractmethod
    def _fetch_paths(self) -> List[str]:
        """Returns the archive path of every game in the source."""

    @abstractmethod
    def get_download_url(self, game_id: str) -> Optional[str]:
        """Returns the archive URL for the game, or None when the ID is unknown."""

    def ensure_cache_is_present(self, force_refresh: bool = False) -> None:
        """Fetches the game list when the cache is missing or a refresh is forced."""
        if force_refresh or not self.cache_file.exists():
            click.echo(f"Downloading game list from {self.source}...")
            try:
                paths = self._fetch_paths()
            except requests.exceptions.RequestException as e:
                raise click.ClickException(f"Could not list games from {self.source}: {e}") from e
            self._write_games_cache(paths)
            click.echo("✅ Game list refreshed successfully.")

    def _write_games_cache(self, paths: List[str]) -> None:
        """Writes games.txt atomically, one line per archive: id<TAB>name<TAB>year<TAB>path."""
        tmp_file = self.cache_file.with_name(self.cache_file.name + ".tmp")
        with open(tmp_file, "w", encoding="utf-8") as f:
            for full_path in paths:
                parsed = self._parse_filename(Path(full_path).name)
                game_id = hashlib.sha1(full_path.encode()).hexdigest()[:8]
                f.write(f"{game_id}\t{parsed['name']}\t{parsed['year'] or ''}\t{full_path}\n")
        os.replace(tmp_file, self.cache_file)

    def _populate_games_data(self) -> None:
        if not self.cache_file.exists():
            return

        self._games_data = []
        self._games_index = {}
        with open(self.cache_file, encoding="utf-8") as f:
            for line in f:
                parts = line.rstrip("\n").split("\t")
                if len(parts) != 4:
                    continue
                game_id, name, year, full_path = parts
                self._games_data.append({
                    "id": game_id,
                    "name": name,
                    "year": year or None,
                    "full_path": full_path,
                })

    def download_game(self, game_id: str, destination: str, force: bool = False) -> Optional[Path]:
        """Downloads the archive via a .part file; returns its path, or None after an error."""
        download_url = self.get_download_url(game_id)
        if not download_url:
            raise FileNotFoundError(f"Game with ID '{game_id}' not found.")

        destination_path = Path(destination)
        destination_path.mkdir(parents=True, exist_ok=True)
        local_zip_path = self.archive_path(game_id, destination_path)
        filename = local_zip_path.name

        if local_zip_path.exists() and not force:
            click.echo(f"'{filename}' already exists in '{destination_path}'. Use --force to overwrite.")
            return local_zip_path

        part_path = local_zip_path.with_name(filename + ".part")
        try:
            with requests.get(
                download_url, headers=self.REQUEST_HEADERS, stream=True, timeout=30
            ) as r:
                r.raise_for_status()
                total_size = int(r.headers.get("content-length", 0))
                bytes_written = 0
                with tqdm.wrapattr(open(part_path, "wb"), "write", miniters=1,
                                   total=total_size, desc=f"Downloading '{filename}'") as fout:
                    for chunk in r.iter_content(chunk_size=8192):
                        fout.write(chunk)
                        bytes_written += len(chunk)

            # A dropped connection can end the stream early; reject the truncated zip.
            if total_size and bytes_written < total_size:
                raise OSError(f"incomplete download: expected {total_size} bytes, got {bytes_written}")

            os.replace(part_path, local_zip_path)
            click.echo(f"Successfully downloaded '{filename}'")
        except (requests.exceptions.RequestException, OSError) as e:
            click.echo(f"\nError downloading '{filename}': {e}", err=True)
            part_path.unlink(missing_ok=True)
            return None
        except BaseException:
            part_path.unlink(missing_ok=True)
            raise

        return local_zip_path

"""S3-compatible object storage collections, read over anonymous HTTPS."""

import xml.etree.ElementTree as ET
from typing import List, Optional, Tuple
from urllib.parse import quote

import click
import requests

from .base import RemoteCatalogCollection


class S3Collection(RemoteCatalogCollection):
    """
    Zip archives in an S3-compatible bucket, reached over anonymous HTTPS.

    Works with AWS S3 and any S3-compatible store (MinIO, Backblaze B2,
    DigitalOcean Spaces, Wasabi, ...). The source URI names the bucket and an
    optional key prefix:

      s3://bucket[/prefix]                    AWS S3, virtual-host style
      s3+https://host[:port]/bucket[/prefix]  any other endpoint, path style
      s3+http://host[:port]/bucket[/prefix]   the same over plain HTTP

    The game list comes from a ListObjectsV2 request and is cached in
    games.txt in the cache directory, one tab-separated line per archive.
    """

    def __init__(self, source: str, cache_dir: str):
        base_url, bucket, prefix = self._parse_source(source)
        super().__init__(source, cache_dir, bucket)
        self.bucket = bucket
        self.prefix = prefix
        self._base_url = base_url

    @staticmethod
    def _parse_source(source: str) -> Tuple[str, str, str]:
        """
        Splits a source URI into the base URL for bucket requests, the bucket
        name and the key prefix. Raises ValueError for a URI it cannot read.
        """
        if source.startswith("s3://"):
            bucket, _, prefix = source[len("s3://"):].partition("/")
            if not bucket:
                raise ValueError(_SOURCE_ERROR.format(source=source))
            return f"https://{bucket}.s3.amazonaws.com", bucket, prefix

        if source.startswith(("s3+https://", "s3+http://")):
            scheme = source[len("s3+"):source.index("://")]
            host, _, path = source[source.index("://") + len("://"):].partition("/")
            bucket, _, prefix = path.partition("/")
            if not host or not bucket:
                raise ValueError(_SOURCE_ERROR.format(source=source))
            return f"{scheme}://{host}/{bucket}", bucket, prefix

        raise ValueError(_SOURCE_ERROR.format(source=source))

    def _fetch_paths(self) -> List[str]:
        return self._list_zip_keys()

    def _list_zip_keys(self) -> List[str]:
        """Lists every .zip key in the bucket under the prefix, following pages."""
        keys: List[str] = []
        token: Optional[str] = None
        while True:
            params = {"list-type": "2"}
            if self.prefix:
                params["prefix"] = self.prefix
            if token:
                params["continuation-token"] = token
            try:
                response = requests.get(
                    f"{self._base_url}/", params=params,
                    headers=self.REQUEST_HEADERS, timeout=30,
                )
                response.raise_for_status()
                token, page = self._parse_list_response(response.text)
            except (requests.exceptions.RequestException, ET.ParseError) as e:
                raise click.ClickException(f"Could not list games from {self.source}: {e}") from e
            keys.extend(page)
            if not token:
                break

        return sorted(key for key in keys if key.lower().endswith(".zip"))

    @staticmethod
    def _local_name(tag: str) -> str:
        """The tag name without its XML namespace."""
        return tag.rsplit("}", 1)[-1]

    @classmethod
    def _parse_list_response(cls, xml_text: str) -> Tuple[Optional[str], List[str]]:
        """Returns the continuation token (None when the list ends) and the keys of a page."""
        root = ET.fromstring(xml_text)
        keys = []
        for element in root.iter():
            if cls._local_name(element.tag) != "Contents":
                continue
            for child in element:
                if cls._local_name(child.tag) == "Key" and child.text:
                    keys.append(child.text)

        truncated = False
        token = None
        for child in root:
            name = cls._local_name(child.tag)
            if name == "IsTruncated":
                truncated = child.text == "true"
            elif name == "NextContinuationToken":
                token = child.text
        return (token if truncated else None), keys

    def get_download_url(self, game_id: str) -> Optional[str]:
        """Returns the object URL for the game, or None when the ID is unknown."""
        game = self.find_game(game_id)
        if not game:
            return None
        return f"{self._base_url}/{quote(game['full_path'])}"


_SOURCE_ERROR = (
    "Invalid S3 source '{source}'. Expected 's3://bucket[/prefix]' or "
    "'s3+https://host[:port]/bucket[/prefix]'."
)

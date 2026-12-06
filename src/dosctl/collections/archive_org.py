import re
from typing import List, Optional
from urllib.parse import quote, unquote

import requests

from .base import RemoteCatalogCollection


class ArchiveOrgCollection(RemoteCatalogCollection):
    """
    Base class for Archive.org collection backends.
    The game list is scraped from the item's archive listing page.
    """

    def __init__(self, source: str, cache_dir: str, collection_name: str):
        super().__init__(source, cache_dir, collection_name)

        # Download URLs use the item name: .../items/ITEM_NAME/file.zip -> archive.org/download/ITEM_NAME
        self.item_name = self.source.split("/")[-2]
        self.download_base_url = f"https://archive.org/download/{self.item_name}"

    def _fetch_paths(self) -> List[str]:
        response = requests.get(self.source, headers=self.REQUEST_HEADERS, timeout=30)
        response.raise_for_status()
        return self._parse_listing(response.text)

    @staticmethod
    def _parse_listing(html_content: str) -> List[str]:
        """The decoded archive path of every .zip link in the listing page."""
        return [unquote(href.split("/")[-1]) for href in re.findall(r'href="(.+?\.zip)"', html_content)]

    def get_download_url(self, game_id: str) -> Optional[str]:
        game = self.find_game(game_id)
        if not game:
            return None
        return self._build_download_url(quote(game["full_path"]))

    def _build_download_url(self, encoded_full_path: str) -> str:
        """Builds the download URL. Override this in subclasses for different URL patterns."""
        raise NotImplementedError("Subclasses must implement _build_download_url")


class TotalDOSCollectionRelease14(ArchiveOrgCollection):
    """
    Specific implementation for Total DOS Collection Release 14.
    """

    def __init__(self, source: str, cache_dir: str):
        super().__init__(source, cache_dir, "Total DOS Collection Release 14")

    def _build_download_url(self, encoded_full_path: str) -> str:
        """
        Builds the download URL specific to TDC Release 14 structure.
        """
        return f"https://archive.org/download/{self.item_name}/TDC_Release_14.zip/{encoded_full_path}"

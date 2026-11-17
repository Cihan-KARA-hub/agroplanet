"""Image store: the worker writes PNGs here, agro-web reads from here. Only the key is in the database."""
from __future__ import annotations

import os
from typing import Protocol


class AssetStore(Protocol):
    def put(self, key: str, data: bytes, content_type: str) -> None: ...


class LocalAssetStore:
    """Local folder (development and single server). An S3-compatible store will be added with the same interface."""

    def __init__(self, root: str):
        self.root = root

    def put(self, key: str, data: bytes, content_type: str) -> None:
        path = os.path.join(self.root, *key.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, path)   # so that a half-written file is not read

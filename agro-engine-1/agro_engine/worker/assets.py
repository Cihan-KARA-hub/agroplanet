"""Görsel deposu: worker PNG'leri buraya yazar, agro-web buradan okur. Veritabanında yalnızca anahtar."""
from __future__ import annotations

import os
from typing import Protocol


class AssetStore(Protocol):
    def put(self, key: str, data: bytes, content_type: str) -> None: ...


class LocalAssetStore:
    """Yerel klasör (geliştirme ve tek sunucu). S3 uyumlu depo aynı arayüzle eklenecek."""

    def __init__(self, root: str):
        self.root = root

    def put(self, key: str, data: bytes, content_type: str) -> None:
        path = os.path.join(self.root, *key.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, path)   # yarım yazılmış dosya okunmasın

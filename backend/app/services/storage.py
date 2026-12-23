"""File storage for report images.

Local disk storage is used in development. The ``StorageBackend`` protocol
keeps the same interface for a future S3-compatible backend.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Protocol

from app.core.config import get_settings


class StorageError(Exception):
    """Raised when a storage key is not valid or cannot be used."""


class StorageBackend(Protocol):
    def save(self, key: str, data: bytes) -> None: ...

    def read(self, key: str) -> bytes: ...

    def delete(self, key: str) -> None: ...


class LocalStorage:
    """Store files under one root directory, outside any web-served folder.

    Keys are relative paths such as ``reports/<report_id>/<file>.jpg``.
    Path traversal and absolute paths are rejected.
    """

    def __init__(self, root: str | Path) -> None:
        self._root = Path(root).resolve()

    @property
    def root(self) -> Path:
        return self._root

    def _resolve(self, key: str) -> Path:
        if not key or key.startswith(("/", "\\")) or "\\" in key:
            raise StorageError("Invalid storage key.")
        parts = Path(key).parts
        if any(part in ("..", "") for part in parts):
            raise StorageError("Invalid storage key.")
        candidate = (self._root / key).resolve()
        if candidate == self._root or not candidate.is_relative_to(self._root):
            raise StorageError("Invalid storage key.")
        return candidate

    def save(self, key: str, data: bytes) -> None:
        path = self._resolve(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = path.with_name(f".{path.name}.tmp")
        temp_path.write_bytes(data)
        os.replace(temp_path, path)

    def read(self, key: str) -> bytes:
        path = self._resolve(key)
        return path.read_bytes()

    def delete(self, key: str) -> None:
        path = self._resolve(key)
        try:
            path.unlink()
        except FileNotFoundError:
            return
        # Remove now-empty report folders but never the storage root.
        parent = path.parent
        while parent != self._root and parent.is_relative_to(self._root):
            try:
                parent.rmdir()
            except OSError:
                break
            parent = parent.parent


def get_storage() -> StorageBackend:
    return LocalStorage(get_settings().upload_dir)

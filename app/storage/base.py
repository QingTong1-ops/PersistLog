"""File storage abstractions."""

from __future__ import annotations

from typing import Protocol


class FileStorage(Protocol):
    def save(self, key: str, data: bytes) -> None: ...

    def read(self, key: str) -> bytes: ...

    def delete(self, key: str) -> None: ...

from __future__ import annotations

from functools import lru_cache

from app.core.config import get_settings
from app.storage.base import FileStorage
from app.storage.local import LocalFileStorage


@lru_cache
def get_storage() -> FileStorage:
    settings = get_settings()
    return LocalFileStorage(settings.storage_dir)

import re
import uuid
from abc import ABC, abstractmethod
from pathlib import Path

from app.core.config import get_settings


class StorageBackend(ABC):
    @abstractmethod
    def save_bytes(self, organization_id: str, document_id: str, version: int, filename: str, data: bytes) -> str:
        """Persist bytes and return an opaque storage key."""

    @abstractmethod
    def read_bytes(self, storage_key: str) -> bytes:
        """Load file bytes by storage key."""

    @abstractmethod
    def delete(self, storage_key: str) -> None:
        """Delete stored object if it exists."""


class LocalStorageBackend(StorageBackend):
    def __init__(self, base_dir: Path | None = None) -> None:
        self.base_dir = (base_dir or get_settings().upload_dir).resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _safe_filename(filename: str) -> str:
        name = Path(filename).name
        cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("._")
        return cleaned[:120] or "document.bin"

    def _resolve_key(self, storage_key: str) -> Path:
        candidate = (self.base_dir / storage_key).resolve()
        if not str(candidate).startswith(str(self.base_dir)):
            raise ValueError("Invalid storage key path traversal attempt")
        return candidate

    def save_bytes(self, organization_id: str, document_id: str, version: int, filename: str, data: bytes) -> str:
        safe_name = self._safe_filename(filename)
        key = f"{organization_id}/{document_id}/v{version}_{uuid.uuid4().hex[:12]}_{safe_name}"
        target = self._resolve_key(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return key

    def read_bytes(self, storage_key: str) -> bytes:
        target = self._resolve_key(storage_key)
        if not target.exists():
            raise FileNotFoundError(f"Stored file not found: {storage_key}")
        return target.read_bytes()

    def delete(self, storage_key: str) -> None:
        target = self._resolve_key(storage_key)
        if target.exists():
            target.unlink()


def get_storage_backend() -> StorageBackend:
    return LocalStorageBackend()

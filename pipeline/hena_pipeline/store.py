"""Raw-response cache on disk, indexed in the raw_documents table.

Every fetched or manually saved source file is kept byte-for-byte under the data
directory (gitignored) and registered once per (source, url). Loaded rows point to
it through raw_document_id, so each value can be traced back to the raw source.
"""

import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from app.models import RawDocument
from sqlalchemy import select
from sqlalchemy.orm import Session

_EXT = {
    "application/json": ".json",
    "application/gzip": ".gz",
    "application/x-gzip": ".gz",
    "text/html": ".html",
    "text/csv": ".csv",
    "text/plain": ".txt",
    "application/pdf": ".pdf",
}


@dataclass
class CachedFile:
    raw: RawDocument
    path: Path

    def read_bytes(self) -> bytes:
        return self.path.read_bytes()


class RawStore:
    def __init__(self, db: Session, data_dir: Path):
        self.db = db
        self.data_dir = data_dir

    def _abs(self, storage_path: str) -> Path:
        return self.data_dir / storage_path

    def lookup(self, source: str, url: str) -> CachedFile | None:
        raw = self.db.scalar(
            select(RawDocument).where(RawDocument.source == source, RawDocument.url == url)
        )
        if raw is None:
            return None
        path = self._abs(raw.storage_path)
        return CachedFile(raw, path) if path.is_file() else None

    def save(
        self, source: str, url: str, content: bytes, *, status: int, content_type: str | None
    ) -> CachedFile:
        digest = hashlib.sha256(url.encode()).hexdigest()
        ext = _EXT.get((content_type or "").split(";")[0].strip().lower(), ".bin")
        rel = Path("raw") / source / digest[:2] / f"{digest}{ext}"
        path = self._abs(rel.as_posix())
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return self._register(source, url, rel.as_posix(), content, status, content_type)

    def register_file(self, source: str, url: str, path: Path, content_type: str) -> CachedFile:
        """Register a file that already sits in the data dir (e.g. saved by hand)."""
        content = path.read_bytes()
        rel = path.resolve().relative_to(self.data_dir.resolve()).as_posix()
        return self._register(source, url, rel, content, 200, content_type)

    def _register(
        self,
        source: str,
        url: str,
        rel: str,
        content: bytes,
        status: int,
        content_type: str | None,
    ) -> CachedFile:
        raw = self.db.scalar(
            select(RawDocument).where(RawDocument.source == source, RawDocument.url == url)
        )
        if raw is None:
            raw = RawDocument(source=source, url=url)
            self.db.add(raw)
        raw.fetched_at = datetime.now(UTC)
        raw.http_status = status
        raw.content_type = content_type
        raw.content_sha256 = hashlib.sha256(content).hexdigest()
        raw.size_bytes = len(content)
        raw.storage_path = rel
        self.db.flush()
        return CachedFile(raw, self._abs(rel))

"""Pipeline configuration from environment variables (see /.env.example)."""

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class PipelineSettings:
    database_url: str
    data_dir: Path
    owner_hash_key: str | None

    @property
    def raw_dir(self) -> Path:
        """Cached raw HTTP responses (gitignored)."""
        return self.data_dir / "raw"

    @property
    def manual_dir(self) -> Path:
        """Pages saved by hand in a normal browser (gitignored)."""
        return self.data_dir / "manual"


def load_settings() -> PipelineSettings:
    return PipelineSettings(
        database_url=os.environ.get(
            "DATABASE_URL", "postgresql+psycopg://hena:hena@localhost:5432/hena"
        ),
        data_dir=Path(os.environ.get("HENA_DATA_DIR", "data")).resolve(),
        owner_hash_key=os.environ.get("HENA_OWNER_HASH_KEY") or None,
    )

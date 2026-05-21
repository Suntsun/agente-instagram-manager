"""Borradores: combinan caption, hashtags y brief visual. Skeleton."""

from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Draft:
    id: str
    caption: str
    hashtags: list[str] = field(default_factory=list)
    visual_brief: str = ""
    media_path: str | None = None
    status: str = "draft"  # draft | validated | approved | published | failed


def save_draft(draft: Draft, drafts_dir: Path) -> Path:
    raise NotImplementedError("Pendiente de implementar.")


def load_draft(draft_id: str, drafts_dir: Path) -> Draft:
    raise NotImplementedError("Pendiente de implementar.")

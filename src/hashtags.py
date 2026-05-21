"""Propuesta de hashtags. Skeleton."""

from dataclasses import dataclass


@dataclass
class HashtagRequest:
    caption: str
    audience: str
    language: str = "es"
    max_count: int = 30


def propose_hashtags(req: HashtagRequest) -> list[str]:
    raise NotImplementedError("Pendiente de implementar.")

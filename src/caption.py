"""Generación de captions para Instagram. Skeleton."""

from dataclasses import dataclass


@dataclass
class CaptionRequest:
    topic: str
    audience: str
    language: str = "es"
    max_length: int = 2200


def generate_caption(req: CaptionRequest) -> str:
    raise NotImplementedError("Pendiente de implementar.")

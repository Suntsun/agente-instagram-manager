"""Ideación visual (briefs). Skeleton."""

from dataclasses import dataclass
from typing import Literal


Format = Literal["feed_square", "feed_vertical", "reel", "carousel"]


@dataclass
class VisualBriefRequest:
    topic: str
    format: Format
    audience: str


@dataclass
class VisualBrief:
    composition: str
    palette: list[str]
    props: list[str]
    references: list[str]


def propose_visual(req: VisualBriefRequest) -> VisualBrief:
    raise NotImplementedError("Pendiente de implementar.")

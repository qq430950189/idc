"""Dataclasses for template execution and normalized offers."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Template:
    id: str
    name: str
    version: str
    type: str
    provider_key: str
    base_url: str
    raw: dict[str, Any]


@dataclass
class RawProduct:
    fields: dict[str, Any]


@dataclass
class NormalizedOffer:
    data: dict[str, Any]
    warnings: list[str] = field(default_factory=list)


@dataclass
class CrawlResult:
    template: Template
    raw_products: list[RawProduct]
    offers: list[NormalizedOffer]
    artifacts: dict[str, str] = field(default_factory=dict)

"""Template execution runtime."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen

from .models import CrawlResult, NormalizedOffer, RawProduct, Template
from .normalizer import normalize
from .parser import parse_detail, parse_response


class SafetyError(RuntimeError):
    """Raised when a request violates template safety rules."""


def run_fixture(template: Template, list_body: str, detail_body: str | None = None) -> CrawlResult:
    parser_spec = template.raw["parser"]["list"]
    raw_items = parse_response(list_body, "html", parser_spec, template.base_url)
    raw_products = []
    offers = []
    detail_spec = template.raw.get("parser", {}).get("detail")
    for item in raw_items:
        merged = dict(item)
        if detail_body and detail_spec:
            merged.update({k: v for k, v in parse_detail(detail_body, detail_spec, template.base_url).items() if v not in (None, "")})
        offer_data, warnings = normalize(merged, template.raw)
        raw_products.append(RawProduct(merged))
        offers.append(NormalizedOffer(offer_data, warnings))
    return CrawlResult(template=template, raw_products=raw_products, offers=offers)


def run_crawl(template: Template, output_dir: str | Path = "data") -> CrawlResult:
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    all_raw: list[RawProduct] = []
    all_offers: list[NormalizedOffer] = []
    artifacts: dict[str, str] = {}
    for index, entry in enumerate(template.raw["request"]["entrypoints"], start=1):
        url = _build_url(template.base_url, entry["url"])
        _check_safe(template, url, entry.get("method", "GET"))
        body = _fetch(url, entry.get("method", "GET"), entry.get("headers", {}))
        artifact_key = f"list_{index}.html" if entry.get("response_type") == "html" else f"list_{index}.json"
        artifact_path = output / artifact_key
        artifact_path.write_text(body, encoding="utf-8")
        artifacts[artifact_key] = str(artifact_path)
        raw_items = parse_response(body, entry.get("response_type", "html"), template.raw["parser"]["list"], template.base_url)
        for raw in raw_items:
            merged = dict(raw)
            detail_cfg = template.raw.get("request", {}).get("detail", {})
            detail_parser = template.raw.get("parser", {}).get("detail")
            if detail_cfg.get("enabled") and detail_parser:
                detail_url = _detail_url(template, detail_cfg, merged)
                if detail_url:
                    _check_safe(template, detail_url, detail_cfg.get("method", "GET"))
                    detail_body = _fetch(detail_url, detail_cfg.get("method", "GET"), detail_cfg.get("headers", {}))
                    detail_artifact = output / f"detail_{len(all_raw)+1}.html"
                    detail_artifact.write_text(detail_body, encoding="utf-8")
                    artifacts[detail_artifact.name] = str(detail_artifact)
                    detail_fields = parse_detail(detail_body, detail_parser, template.base_url)
                    merged.update({k: v for k, v in detail_fields.items() if v not in (None, "")})
            offer_data, warnings = normalize(merged, template.raw)
            all_raw.append(RawProduct(merged))
            all_offers.append(NormalizedOffer(offer_data, warnings))
    snapshot_path = output / "offers.json"
    snapshot_path.write_text(json.dumps([offer.data for offer in all_offers], ensure_ascii=False, indent=2), encoding="utf-8")
    artifacts["offers"] = str(snapshot_path)
    return CrawlResult(template=template, raw_products=all_raw, offers=all_offers, artifacts=artifacts)


def summarize(result: CrawlResult) -> dict[str, Any]:
    return {
        "template_id": result.template.id,
        "template_version": result.template.version,
        "raw_product_count": len(result.raw_products),
        "normalized_count": len(result.offers),
        "warnings": [warning for offer in result.offers for warning in offer.warnings],
        "products": [offer.data for offer in result.offers],
        "artifacts": result.artifacts,
    }


def _fetch(url: str, method: str, headers: dict[str, str]) -> str:
    request = Request(url, method=method.upper(), headers=headers or {})
    with urlopen(request, timeout=20) as response:  # noqa: S310 - user-provided templates are safety-checked before this call
        return response.read().decode(response.headers.get_content_charset() or "utf-8", errors="replace")


def _build_url(base_url: str, path: str) -> str:
    if path.startswith("http://") or path.startswith("https://") or path.startswith("file://"):
        return path
    return urljoin(base_url.rstrip("/") + "/", path.lstrip("/"))


def _detail_url(template: Template, detail_cfg: dict[str, Any], raw: dict[str, Any]) -> str | None:
    if detail_cfg.get("url_from_field"):
        value = raw.get(detail_cfg["url_from_field"])
        return _build_url(template.base_url, str(value)) if value else None
    if detail_cfg.get("url"):
        url = str(detail_cfg["url"])
        for key, value in raw.items():
            url = url.replace("{raw." + key + "}", str(value))
        return _build_url(template.base_url, url)
    return None


def _check_safe(template: Template, url: str, method: str) -> None:
    safety = template.raw.get("safety", {})
    method = method.upper()
    allowed = {str(item).upper() for item in safety.get("allowed_methods", ["GET", "HEAD"])}
    if method not in allowed:
        raise SafetyError(f"method blocked: {method}")
    parsed_base = urlparse(template.base_url)
    parsed_url = urlparse(url)
    if parsed_base.scheme in {"http", "https"} and parsed_url.netloc != parsed_base.netloc:
        raise SafetyError(f"cross-domain request blocked: {url}")
    lowered = url.lower()
    for keyword in safety.get("blocked_url_keywords", []):
        if str(keyword).lower() in lowered:
            raise SafetyError(f"blocked keyword in URL: {keyword}")

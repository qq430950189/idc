"""Template loading and validation."""
from __future__ import annotations

from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from .models import Template
from .simple_yaml import load_file

SUPPORTED_TEMPLATE_TYPES = {"html", "api", "mixed"}
SUPPORTED_FIELD_TYPES = {"text", "text_list", "attr", "html", "json_path", "concat_json_paths", "constant", "regex"}
DANGEROUS_KEYWORDS = {
    "pay", "payment", "checkout", "submit", "createorder", "addorder", "renew", "upgrade",
    "cancel", "terminate", "ticket", "invoice", "profile", "balance",
}


class TemplateValidationError(ValueError):
    """Raised when a template cannot be safely executed."""


def load_template(path: str | Path) -> Template:
    raw = load_file(path)
    validate_template_dict(raw)
    return Template(
        id=str(raw["id"]),
        name=str(raw.get("name", raw["id"])),
        version=str(raw["version"]),
        type=str(raw["type"]),
        provider_key=str(raw["provider_key"]),
        base_url=str(raw["base_url"]).rstrip("/"),
        raw=raw,
    )


def validate_template_dict(raw: dict[str, Any]) -> None:
    for key in ["id", "version", "type", "provider_key", "base_url", "request", "parser"]:
        if key not in raw:
            raise TemplateValidationError(f"missing required key: {key}")
    if raw["type"] not in SUPPORTED_TEMPLATE_TYPES:
        raise TemplateValidationError(f"unsupported template type: {raw['type']}")
    parsed = urlparse(str(raw["base_url"]))
    if parsed.scheme not in {"http", "https", "file"}:
        raise TemplateValidationError("base_url must be http(s) or file URL")
    safety = raw.get("safety", {})
    if safety.get("readonly") is not True:
        raise TemplateValidationError("safety.readonly must be true")
    allowed_methods = {str(m).upper() for m in safety.get("allowed_methods", ["GET", "HEAD"])}
    for method in allowed_methods:
        if method not in {"GET", "HEAD"}:
            raise TemplateValidationError(f"method not allowed in readonly template: {method}")
    request = raw["request"]
    entrypoints = request.get("entrypoints")
    if not isinstance(entrypoints, list) or not entrypoints:
        raise TemplateValidationError("request.entrypoints must contain at least one entrypoint")
    for entry in entrypoints:
        _validate_request(entry, allowed_methods)
    detail = request.get("detail", {})
    if detail.get("enabled"):
        _validate_request(detail, allowed_methods, detail=True)
        if not detail.get("url_from_field") and not detail.get("url"):
            raise TemplateValidationError("detail requires url_from_field or url")
    parser = raw["parser"]
    if "list" not in parser:
        raise TemplateValidationError("parser.list is required")
    _validate_parser(parser["list"])
    if "detail" in parser:
        _validate_parser(parser["detail"], require_container=False)
    fields = parser["list"].get("fields", {})
    for required in ["name", "price_text"]:
        if required not in fields or fields[required].get("required") is not True:
            raise TemplateValidationError(f"parser.list.fields.{required} must exist and be required")


def _validate_request(request: dict[str, Any], allowed_methods: set[str], detail: bool = False) -> None:
    method = str(request.get("method", "GET")).upper()
    if method not in allowed_methods:
        raise TemplateValidationError(f"request method {method} not allowed")
    url = str(request.get("url") or request.get("url_from_field") or "")
    lowered = url.lower()
    for keyword in DANGEROUS_KEYWORDS:
        if keyword in lowered:
            raise TemplateValidationError(f"dangerous URL keyword blocked: {keyword}")
    if not detail and "url" not in request:
        raise TemplateValidationError("entrypoint url is required")


def _validate_parser(parser: dict[str, Any], require_container: bool = True) -> None:
    parser_type = parser.get("type")
    if parser_type not in {"html", "json"}:
        raise TemplateValidationError(f"unsupported parser type: {parser_type}")
    if require_container and parser_type == "html" and not parser.get("product_container"):
        raise TemplateValidationError("html list parser requires product_container")
    fields = parser.get("fields", {})
    if not isinstance(fields, dict) or not fields:
        raise TemplateValidationError("parser fields are required")
    for name, spec in fields.items():
        field_type = spec.get("type")
        if field_type not in SUPPORTED_FIELD_TYPES:
            raise TemplateValidationError(f"unsupported field type for {name}: {field_type}")
        if parser_type == "html" and field_type in {"text", "text_list", "attr", "html"} and not spec.get("selector"):
            raise TemplateValidationError(f"html field {name} requires selector")
        if parser_type == "json" and field_type == "json_path" and not spec.get("path"):
            raise TemplateValidationError(f"json field {name} requires path")

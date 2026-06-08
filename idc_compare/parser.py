"""HTML and JSON parsing according to template field specs."""
from __future__ import annotations

import re
from typing import Any
from urllib.parse import urljoin

from .html_query import Node, parse_html, select_all, select_first


class ParseError(ValueError):
    """Raised when parser configuration is invalid."""


def parse_response(body: str, response_type: str, parser_spec: dict[str, Any], base_url: str) -> list[dict[str, Any]]:
    if parser_spec.get("type") == "html":
        root = parse_html(body)
        containers = select_all(root, parser_spec["product_container"])
        return [_parse_html_fields(container, parser_spec.get("fields", {}), base_url) for container in containers]
    data = parse_json_body(body)
    items = _get_path(data, parser_spec.get("root_path"))
    if items is None:
        items = data
    if not isinstance(items, list):
        items = [items]
    return [_parse_json_fields(item, parser_spec.get("fields", {}), base_url) for item in items]


def parse_detail(body: str, parser_spec: dict[str, Any], base_url: str) -> dict[str, Any]:
    if parser_spec.get("type") == "html":
        root = parse_html(body)
        return _parse_html_fields(root, parser_spec.get("fields", {}), base_url)
    data = parse_json_body(body)
    root_data = _get_path(data, parser_spec.get("root_path")) if parser_spec.get("root_path") else data
    return _parse_json_fields(root_data, parser_spec.get("fields", {}), base_url)


def parse_json_body(body: str) -> Any:
    import json

    return json.loads(body)


def _parse_html_fields(root: Node, fields: dict[str, Any], base_url: str) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for name, spec in fields.items():
        value = _html_field(root, spec, base_url)
        value = _apply_regex(value, spec)
        if spec.get("required") and _empty(value):
            result.setdefault("_warnings", []).append(f"required field missing: {name}")
        result[name] = value
    return result


def _html_field(root: Node, spec: dict[str, Any], base_url: str) -> Any:
    field_type = spec.get("type")
    if field_type == "constant":
        return spec.get("value")
    if field_type == "regex":
        return spec.get("source", "")
    selector = spec.get("selector", "")
    if field_type == "text":
        node = select_first(root, selector)
        return node.text() if node else None
    if field_type == "text_list":
        joiner = spec.get("join", " / ")
        values = [node.text() for node in select_all(root, selector) if node.text()]
        return joiner.join(values) if values else None
    if field_type == "attr":
        node = select_first(root, selector)
        value = node.attr(spec.get("attr", "")) if node else None
        if value and spec.get("absolutize"):
            value = urljoin(base_url + "/", value)
        return value
    if field_type == "html":
        node = select_first(root, selector)
        return node.text() if node else None
    raise ParseError(f"unsupported html field type: {field_type}")


def _parse_json_fields(data: Any, fields: dict[str, Any], base_url: str) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for name, spec in fields.items():
        field_type = spec.get("type")
        if field_type == "json_path":
            value = _get_path(data, spec.get("path"))
        elif field_type == "concat_json_paths":
            joiner = spec.get("join", " / ")
            parts = [_get_path(data, path) for path in spec.get("paths", [])]
            value = joiner.join(str(part) for part in parts if part not in (None, "")) or None
        elif field_type == "constant":
            value = spec.get("value")
        elif field_type == "regex":
            value = spec.get("source", "")
        else:
            value = None
        value = _apply_regex(value, spec)
        if name.endswith("url") and value and spec.get("absolutize"):
            value = urljoin(base_url + "/", str(value))
        if spec.get("required") and _empty(value):
            result.setdefault("_warnings", []).append(f"required field missing: {name}")
        result[name] = value
    return result


def _get_path(data: Any, path: str | None) -> Any:
    if path in (None, ""):
        return data
    current = data
    for part in str(path).split("."):
        if isinstance(current, dict):
            current = current.get(part)
        elif isinstance(current, list):
            try:
                current = current[int(part)]
            except (ValueError, IndexError):
                return None
        else:
            return None
    return current


def _apply_regex(value: Any, spec: dict[str, Any]) -> Any:
    pattern = spec.get("regex")
    if not pattern or value is None:
        return value
    match = re.search(pattern, str(value), re.IGNORECASE)
    if not match:
        return None
    return match.group(1) if match.groups() else match.group(0)


def _empty(value: Any) -> bool:
    return value is None or value == "" or value == []

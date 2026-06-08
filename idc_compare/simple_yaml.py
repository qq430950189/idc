"""Small YAML subset loader used to avoid mandatory runtime dependencies.

It supports the template subset used by this project: indentation-based maps,
list items, inline lists, quoted strings, booleans, nulls, numbers and comments.
For production, this module can be replaced by PyYAML without changing callers.
"""
from __future__ import annotations

import ast
import json
import re
from pathlib import Path
from typing import Any


class TemplateSyntaxError(ValueError):
    """Raised when the lightweight YAML parser cannot read a file."""


def load_file(path: str | Path) -> dict[str, Any]:
    text = Path(path).read_text(encoding="utf-8")
    return loads(text)


def loads(text: str) -> dict[str, Any]:
    stripped = text.lstrip()
    if stripped.startswith("{"):
        data = json.loads(text)
    else:
        data = _parse_yaml_subset(text)
    if not isinstance(data, dict):
        raise TemplateSyntaxError("template root must be a mapping")
    return data


def _parse_yaml_subset(text: str) -> Any:
    lines = _prepare_lines(text)
    if not lines:
        return {}
    value, index = _parse_block(lines, 0, lines[0][0])
    if index != len(lines):
        raise TemplateSyntaxError(f"unexpected content at line {lines[index][2]}")
    return value


def _prepare_lines(text: str) -> list[tuple[int, str, int]]:
    prepared: list[tuple[int, str, int]] = []
    for lineno, raw in enumerate(text.splitlines(), start=1):
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        without_comment = _strip_comment(raw.rstrip())
        if not without_comment.strip():
            continue
        indent = len(without_comment) - len(without_comment.lstrip(" "))
        if indent % 2:
            raise TemplateSyntaxError(f"indent must use multiples of 2 spaces at line {lineno}")
        prepared.append((indent, without_comment.strip(), lineno))
    return prepared


def _strip_comment(line: str) -> str:
    in_single = False
    in_double = False
    escaped = False
    for i, ch in enumerate(line):
        if escaped:
            escaped = False
            continue
        if ch == "\\" and in_double:
            escaped = True
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif ch == "#" and not in_single and not in_double:
            if i == 0 or line[i - 1].isspace():
                return line[:i].rstrip()
    return line


def _parse_block(lines: list[tuple[int, str, int]], index: int, indent: int) -> tuple[Any, int]:
    if index >= len(lines):
        return {}, index
    current_indent, content, _ = lines[index]
    if current_indent != indent:
        raise TemplateSyntaxError("invalid indentation")
    if content.startswith("- "):
        return _parse_list(lines, index, indent)
    return _parse_map(lines, index, indent)


def _parse_map(lines: list[tuple[int, str, int]], index: int, indent: int) -> tuple[dict[str, Any], int]:
    result: dict[str, Any] = {}
    while index < len(lines):
        line_indent, content, lineno = lines[index]
        if line_indent < indent:
            break
        if line_indent > indent:
            raise TemplateSyntaxError(f"unexpected indentation at line {lineno}")
        if content.startswith("- "):
            break
        key, sep, value_text = content.partition(":")
        if not sep:
            raise TemplateSyntaxError(f"expected key/value at line {lineno}")
        key = key.strip()
        value_text = value_text.strip()
        index += 1
        if value_text == "":
            if index < len(lines) and lines[index][0] > line_indent:
                value, index = _parse_block(lines, index, lines[index][0])
            else:
                value = {}
        else:
            value = _parse_scalar(value_text)
        result[key] = value
    return result, index


def _parse_list(lines: list[tuple[int, str, int]], index: int, indent: int) -> tuple[list[Any], int]:
    result: list[Any] = []
    while index < len(lines):
        line_indent, content, lineno = lines[index]
        if line_indent < indent:
            break
        if line_indent != indent or not content.startswith("- "):
            break
        item_text = content[2:].strip()
        index += 1
        if item_text == "":
            if index < len(lines) and lines[index][0] > line_indent:
                item, index = _parse_block(lines, index, lines[index][0])
            else:
                item = None
        elif _looks_like_inline_map(item_text):
            item = _parse_inline_map_item(item_text)
            if index < len(lines) and lines[index][0] > line_indent:
                child, index = _parse_block(lines, index, lines[index][0])
                if isinstance(child, dict):
                    item.update(child)
                else:
                    raise TemplateSyntaxError(f"list item child must be mapping at line {lineno}")
        else:
            item = _parse_scalar(item_text)
            if index < len(lines) and lines[index][0] > line_indent:
                raise TemplateSyntaxError(f"scalar list item cannot have children at line {lineno}")
        result.append(item)
    return result, index


def _looks_like_inline_map(text: str) -> bool:
    return bool(re.match(r"^[A-Za-z0-9_.-]+\s*:", text))


def _parse_inline_map_item(text: str) -> dict[str, Any]:
    key, _, value = text.partition(":")
    return {key.strip(): _parse_scalar(value.strip()) if value.strip() else {}}


def _parse_scalar(value: str) -> Any:
    if value in {"null", "Null", "NULL", "~"}:
        return None
    if value in {"true", "True", "TRUE"}:
        return True
    if value in {"false", "False", "FALSE"}:
        return False
    if value.startswith("[") or value.startswith("{"):
        try:
            return ast.literal_eval(value)
        except Exception:
            try:
                return json.loads(value)
            except Exception as exc:
                raise TemplateSyntaxError(f"invalid inline value: {value}") from exc
    if (value.startswith('"') and value.endswith('"')) or (value.startswith("'") and value.endswith("'")):
        # Preserve regex backslashes in template strings; this YAML subset does not
        # need full escape processing for quoted scalars.
        return value[1:-1]
    if re.fullmatch(r"-?\d+", value):
        return int(value)
    if re.fullmatch(r"-?\d+\.\d+", value):
        return float(value)
    return value

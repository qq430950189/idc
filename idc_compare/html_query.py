"""Tiny HTML tree and CSS-subset query helpers."""
from __future__ import annotations

from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Iterable


@dataclass
class Node:
    tag: str
    attrs: dict[str, str] = field(default_factory=dict)
    children: list["Node"] = field(default_factory=list)
    text_parts: list[str] = field(default_factory=list)
    parent: "Node | None" = None

    def text(self) -> str:
        parts = list(self.text_parts)
        for child in self.children:
            parts.append(child.text())
        return " ".join(" ".join(parts).split())

    def attr(self, name: str) -> str | None:
        return self.attrs.get(name)

    def descendants(self) -> Iterable["Node"]:
        for child in self.children:
            yield child
            yield from child.descendants()


class _Parser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = Node("__root__")
        self.stack = [self.root]

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        node = Node(tag.lower(), {k.lower(): v or "" for k, v in attrs}, parent=self.stack[-1])
        self.stack[-1].children.append(node)
        if tag.lower() not in {"br", "hr", "img", "input", "meta", "link"}:
            self.stack.append(node)

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        for idx in range(len(self.stack) - 1, 0, -1):
            if self.stack[idx].tag == tag:
                del self.stack[idx:]
                break

    def handle_data(self, data: str) -> None:
        if data.strip():
            self.stack[-1].text_parts.append(data.strip())


def parse_html(html: str) -> Node:
    parser = _Parser()
    parser.feed(html)
    return parser.root


def select_all(root: Node, selector: str) -> list[Node]:
    results: list[Node] = []
    seen: set[int] = set()
    for part in selector.split(","):
        part = part.strip()
        if not part:
            continue
        matches = _select_sequence(root, part.split())
        for node in matches:
            ident = id(node)
            if ident not in seen:
                results.append(node)
                seen.add(ident)
    return results


def select_first(root: Node, selector: str) -> Node | None:
    matches = select_all(root, selector)
    return matches[0] if matches else None


def _select_sequence(root: Node, tokens: list[str]) -> list[Node]:
    current = [root]
    for token in tokens:
        next_nodes: list[Node] = []
        for node in current:
            for candidate in node.descendants():
                if _matches(candidate, token):
                    next_nodes.append(candidate)
        current = next_nodes
    return current


def _matches(node: Node, token: str) -> bool:
    attr_name: str | None = None
    if "[" in token and token.endswith("]"):
        token, attr_name = token[:-1].split("[", 1)
        attr_name = attr_name.lower()
    tag = None
    class_name = None
    ident = None
    if token.startswith("."):
        class_name = token[1:]
    elif token.startswith("#"):
        ident = token[1:]
    elif "." in token:
        tag, class_name = token.split(".", 1)
        tag = tag.lower()
    elif token:
        tag = token.lower()
    if tag and node.tag != tag:
        return False
    if ident and node.attrs.get("id") != ident:
        return False
    if class_name:
        classes = node.attrs.get("class", "").split()
        if class_name not in classes:
            return False
    if attr_name and attr_name not in node.attrs:
        return False
    return True

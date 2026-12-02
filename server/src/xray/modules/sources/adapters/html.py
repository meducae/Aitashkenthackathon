"""Minimal HTML table reader for the public pages we parse (no external dependency, no script execution)."""

from __future__ import annotations

import re
from html.parser import HTMLParser


class _Tables(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tables: list[list[list[str]]] = []
        self.selected: dict[str, str] = {}  # select id -> text of the selected option
        self._stack: list[list[list[str]]] = []
        self._cell: list[str] | None = None
        self._select: str | None = None
        self._option_selected = False
        self._option_text: list[str] = []
        self._in_option = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = dict(attrs)
        if tag == "table":
            self._stack.append([])
        elif tag == "tr" and self._stack:
            self._stack[-1].append([])
        elif tag in ("td", "th") and self._stack:
            self._cell = []
        elif tag == "br" and self._cell is not None:
            self._cell.append(" ")
        elif tag == "select":
            self._select = a.get("id") or a.get("name")
        elif tag == "option" and self._select:
            self._in_option = True
            self._option_selected = "selected" in a
            self._option_text = []

    def handle_endtag(self, tag: str) -> None:
        if tag in ("td", "th") and self._cell is not None and self._stack:
            text = re.sub(r"\s+", " ", "".join(self._cell)).strip()
            if not self._stack[-1]:
                self._stack[-1].append([])
            self._stack[-1][-1].append(text)
            self._cell = None
        elif tag == "table" and self._stack:
            self.tables.append([r for r in self._stack.pop() if r])
        elif tag == "option" and self._in_option:
            if self._option_selected and self._select:
                self.selected[self._select] = re.sub(r"\s+", " ", "".join(self._option_text)).strip()
            self._in_option = False
        elif tag == "select":
            self._select = None

    def handle_data(self, data: str) -> None:
        if self._cell is not None:
            self._cell.append(data)
        if self._in_option:
            self._option_text.append(data)


def read_tables(html: str) -> tuple[list[list[list[str]]], dict[str, str]]:
    """All tables (rows of cell texts) and the selected option of each <select>."""
    parser = _Tables()
    parser.feed(html)
    parser.close()
    return parser.tables, parser.selected


def find_table(tables: list[list[list[str]]], header: tuple[str, ...]) -> list[list[str]] | None:
    """The first table whose first row starts with `header` (exact cell texts)."""
    for table in tables:
        if table and tuple(table[0][: len(header)]) == header:
            return table
    return None

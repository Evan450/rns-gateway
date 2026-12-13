# sexpr.py - minimal reader/writer for KiCad's s-expression files.
# Copyright (C) 2026 Discover! Interactive. GPL-3.0-or-later.
"""Parse KiCad files into nested Python lists and write them back.

Atoms stay strings. A quoted string is kept as a Q (str subclass) so the writer
knows to quote it again; bare atoms (numbers, keywords) are plain str.
"""
from __future__ import annotations


class Q(str):
    """A string that was quoted in the source and must be quoted on output."""


def parse(text: str):
    pos = 0
    n = len(text)

    def skip():
        nonlocal pos
        while pos < n and text[pos] in " \t\r\n":
            pos += 1

    def item():
        nonlocal pos
        skip()
        c = text[pos]
        if c == "(":
            pos += 1
            out = []
            while True:
                skip()
                if text[pos] == ")":
                    pos += 1
                    return out
                out.append(item())
        if c == '"':
            pos += 1
            buf = []
            while text[pos] != '"':
                if text[pos] == "\\":
                    pos += 1
                    buf.append({"n": "\n", "t": "\t"}.get(text[pos], text[pos]))
                else:
                    buf.append(text[pos])
                pos += 1
            pos += 1
            return Q("".join(buf))
        start = pos
        while pos < n and text[pos] not in " \t\r\n()":
            pos += 1
        return text[start:pos]

    return item()


def _atom(a) -> str:
    if isinstance(a, Q):
        return '"' + a.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'
    return str(a)


def dump(node, indent: int = 0) -> str:
    """Write a node in KiCad's own layout: one list per line, tabs for depth."""
    if not isinstance(node, list):
        return _atom(node)
    if all(not isinstance(x, list) for x in node):
        return "(" + " ".join(_atom(x) for x in node) + ")"
    tab = "\t" * (indent + 1)
    head = []
    i = 0
    while i < len(node) and not isinstance(node[i], list):
        head.append(_atom(node[i]))
        i += 1
    parts = ["(" + " ".join(head)]
    for x in node[i:]:
        parts.append("\n" + tab + dump(x, indent + 1))
    parts.append("\n" + "\t" * indent + ")")
    return "".join(parts)


def find(node, key):
    """First direct child list whose head is `key`, or None."""
    for x in node:
        if isinstance(x, list) and x and x[0] == key:
            return x
    return None


def find_all(node, key):
    return [x for x in node if isinstance(x, list) and x and x[0] == key]


def walk(node):
    """Every list in the tree, depth first."""
    if isinstance(node, list):
        yield node
        for x in node:
            yield from walk(x)

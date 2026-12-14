"""Shared helpers for the sector models rendered in your standard 30-year structure (broker, bank, holdco)."""
from __future__ import annotations

import copy

import numpy as np

CASES = ["Highly Conservative", "Conservative", "Base", "Optimistic", "Highly Optimistic"]


def v(x):
    return x["value"] if isinstance(x, dict) and "value" in x else x


def path(anchors, N: int) -> np.ndarray:
    """Anchors {year: value} (years 1..N) -> yearly path, linear in between, flat outside. A number = flat path."""
    if not isinstance(anchors, dict):
        return np.full(N, float(anchors))
    if "value" in anchors and not any(str(k).lstrip("-").isdigit() for k in anchors):   # {value, source}: a flat input
        return np.full(N, float(anchors["value"]))
    a = {int(k): float(v(x)) for k, x in anchors.items() if str(k).lstrip("-").isdigit()}
    ys = sorted(a)
    return np.interp(np.arange(1, N + 1), ys, [a[y] for y in ys])


def _set(node, parts: list[str], value):
    """Set a dotted path inside dicts and lists of {name: ...} items (list items addressed by their name)."""
    k = parts[0]
    if isinstance(node, list):
        item = next((x for x in node if str(x.get("name")) == k), None)
        if item is None:
            raise KeyError(f"no list item named {k!r}")
        nxt = item
    else:
        if len(parts) == 1:
            node[k] = {**node[k], "value": value} if isinstance(node.get(k), dict) and "value" in node[k] else value
            return
        nxt = node.setdefault(k, {})
    if len(parts) == 1:
        raise KeyError("path ends on a list item")
    _set(nxt, parts[1:], value)


def apply_overrides(b: dict, ovs: list[dict], prefix: str, cases: list[str]) -> dict:
    """Overrides keyed '<prefix>.<path>' where <path> walks the yaml; 'cases.all.<driver>' sets every case.
    Inside segment lists, items are addressed by name: '<prefix>.segments.<name>.cases.Base.growth'."""
    b = copy.deepcopy(b)
    for o in ovs or []:
        parts = o["key"].split(".")
        if parts[0] != prefix:
            continue
        parts = parts[1:]
        if parts[0] == "params" or parts[0] not in ("cases", "segments", "central"):
            parts = parts if parts[0] == "params" else ["params", *parts]
        if "all" in parts:
            i = parts.index("all")
            for c in cases:
                _set(b, parts[:i] + [c] + parts[i + 1:], o["value"])
        else:
            _set(b, parts, o["value"])
    return b

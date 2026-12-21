"""Repository paths and YAML loading."""
from __future__ import annotations

import os
from pathlib import Path

import yaml

from .schema import Assumptions, Quality


def root() -> Path:
    env = os.environ.get("EXPANSE_ROOT")
    if env:
        return Path(env)
    here = Path.cwd()
    for p in [here, *here.parents]:
        if (p / "profile.yaml").exists() and (p / "companies").exists():
            return p
    return Path(__file__).resolve().parents[2]


def company_dir(ticker: str) -> Path:
    """companies/<TICKER>; short aliases resolve to an existing folder (LAGR → ACME, HEI → ACME, KARNEL → ACME)."""
    base = root() / "companies"
    t = ticker.upper()
    if (base / t).exists() or not base.exists():
        return base / t
    hits = [p for p in base.iterdir() if p.is_dir() and p.name.split("-")[0] == t.split("-")[0] and not p.name.startswith("_")]
    return hits[0] if len(hits) == 1 else base / t


def load_yaml(path: Path) -> dict:
    with open(path) as f:
        return yaml.safe_load(f)


class DraftIncomplete(ValueError):
    pass


def load_assumptions(ticker: str, path: Path | None = None) -> Assumptions:
    from .draft import count_todos

    d = load_yaml(path or company_dir(ticker) / "assumptions.yaml")
    todos = count_todos(d)
    if todos:
        raise DraftIncomplete(f"{len(todos)} TODO field(s) still to fill (judgement): " + ", ".join(todos))
    return Assumptions.model_validate(d)


def load_quality(ticker: str, path: Path | None = None) -> Quality | None:
    p = path or company_dir(ticker) / "quality.yaml"
    return Quality.model_validate(load_yaml(p)) if p.exists() else None


def load_profile() -> dict:
    return load_yaml(root() / "profile.yaml")

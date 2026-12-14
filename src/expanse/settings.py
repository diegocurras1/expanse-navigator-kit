"""User settings (2026-12-10): everything personal that the code needs lives in settings.yaml at the repo root, so the
engine itself carries no names, tickers, paths or contacts. Missing keys fall back to neutral defaults (used by the kit)."""
from __future__ import annotations

from functools import lru_cache

import yaml

from .io import root

DEFAULTS = {
    "display_name": "You",                  # shown in the UI and reports ("Your model" is used where possible)
    "owner_first_name": None,               # internal/legacy first name replaced by display_name in displayed text
    "sec_user_agent": "Expanse Navigator research contact@example.com",   # SEC asks for a contact in the User-Agent
    "local_notes_dir": None,                # e.g. "your notes folder (settings.yaml: local_notes_dir)": folders named after tickers are scanned by `expanse sources`
    "local_scan_parent": False,             # also scan sibling folders of the repo named after a ticker (deep dives)
    "local_scan_exclude": [],               # sibling folder names never scanned
    "github_repo": None,                    # owner/repo used by `expanse backup`
    "serial_main": [],                      # tickers whose main model is the serial (40-year) structure
    "speculative": [],                      # speculative-sleeve tickers; holdings.yaml sleeves also count
    "muse_export": False,                   # nightly push of data/expanse to the Muse repo (expanse export)
    "aliases": {},                          # ticker -> extra names for filing / folder matching
    "news_aliases": {},                     # ticker -> names that must appear in a headline
    "examples": {"ticker": "ACME", "ticker2": "ACME2", "yahoo_non_us": "ACME.TO", "trade": "trimmed ACME after Q3"},
    "regional_stress": {},                  # name -> {label, tickers, note}: optional extra stress scenarios
}


@lru_cache(maxsize=1)
def get() -> dict:
    p = root() / "settings.yaml"
    d = yaml.safe_load(p.read_text()) if p.exists() else {}
    out = {**DEFAULTS, **(d or {})}
    out["examples"] = {**DEFAULTS["examples"], **((d or {}).get("examples") or {})}
    return out


def speculative_tickers() -> list[str]:
    """Speculative names: settings list, else every holding labelled speculative in holdings.yaml."""
    s = list(get()["speculative"] or [])
    try:
        h = yaml.safe_load((root() / "portfolio" / "holdings.yaml").read_text()) or {}
        s += [p["ticker"] for p in h.get("positions") or [] if p.get("sleeve") == "speculative" and p["ticker"] not in s]
    except Exception:  # noqa: BLE001
        pass
    return s

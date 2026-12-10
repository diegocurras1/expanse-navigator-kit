"""your accept / reject decisions on proposed model changes -> companies/<T>/decisions.yaml (append-only log).
Merged at load time by unified.merge_decisions (accepted = override with your ruling; rejected = contrast only)."""
from __future__ import annotations

import datetime as dt

import yaml

from .io import company_dir, root


def decide(t: str, name: str, decision: str, note: str | None = None) -> dict:
    if decision not in ("accepted", "rejected", "reset"):
        raise ValueError("decision must be accepted | rejected | reset")
    t = company_dir(t).name
    u = yaml.safe_load((company_dir(t) / "unified.yaml").read_text())
    names = [c.get("name") for c in u.get("contrast") or []]
    if name not in names:
        raise KeyError(f"{t}: no contrast item named {name!r}")
    p = company_dir(t) / "decisions.yaml"
    d = yaml.safe_load(p.read_text()) if p.exists() else None
    d = d or {"ticker": t, "note": "your decisions on proposed items (UI inbox / expanse decide). Latest entry per item wins.",
              "decisions": [], "history": []}
    d.setdefault("history", [])
    rec = {"name": name, "decision": decision, "date": str(dt.date.today()), "note": note}
    d["history"].append(rec)
    d["decisions"] = [x for x in d.get("decisions") or [] if x["name"] != name]
    if decision != "reset":
        d["decisions"].append(rec)
    p.write_text(yaml.safe_dump(d, sort_keys=False, allow_unicode=True))
    # journal line (decision record)
    jp = root() / "portfolio" / "journal.md"
    if jp.exists() and decision != "reset":
        with open(jp, "a") as f:
            f.write(f"\n- {dt.date.today()} — {t} — model input {decision}: \"{name}\"" + (f" ({note})" if note else "")
                    + " [decisions.yaml, via UI/CLI]\n")
    return rec

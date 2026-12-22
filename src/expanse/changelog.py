"""Change log between two runs, classified into the five required categories.

Classification of each changed input (by its provenance `type` and fields):
  - price moves            : market.price.*, market.fx_*
  - new facts              : input whose type is reported/consensus and whose source or date changed
  - modelling corrections  : entries listed in the new run's `corrections:` note file, or schema/structure changes
                             (variant, sbc_treatment, exit.metric, keys added/removed)
  - changed assumptions    : any other value change (assumption / judgement / adjusted / calc)
  - unchanged assumptions  : inputs with identical values
"""
from __future__ import annotations

import json
from pathlib import Path

import yaml
from .legacy import upgrade as _legacy_upgrade

STRUCTURAL = ("variant", "sbc_treatment", "exit.metric")


def _flatten(d, prefix=""):
    out = {}
    if isinstance(d, dict):
        if "value" in d and "type" in d or {"y1", "y5", "y10", "y15"} <= set(d):
            out[prefix] = d
            return out
        for k, v in d.items():
            out.update(_flatten(v, f"{prefix}.{k}" if prefix else k))
    elif isinstance(d, list):
        for i, v in enumerate(d):
            out.update(_flatten(v, f"{prefix}[{i}]"))
    else:
        out[prefix] = d
    return out


def _val(x):
    if isinstance(x, dict):
        if "value" in x:
            return x["value"]
        if "y1" in x:
            return [x.get(k) for k in ("y1", "y5", "y10", "y15")]
    return x


IGNORE = ("as_of", "narrative", "note", "rationale", "description", "evidence")


def _unified_inputs(d: Path) -> dict:
    """Flattened inputs of a unified run: unified.yaml facts/roll-forward/overrides + your sheet judgement inputs."""
    u = yaml.safe_load((d / "unified.yaml").read_text())
    dd = yaml.safe_load((d / "sheet_dcf.yaml").read_text()) if (d / "sheet_dcf.yaml").exists() else {}
    out = {"main": u.get("main"), "cross_check": u.get("cross_check")}
    for k, v in (u.get("facts") or {}).items():
        out[f"facts.{k}"] = {**v, "type": v.get("type", "reported")} if isinstance(v, dict) else v
    for k, v in (u.get("roll_forward") or {}).items():
        out[f"roll_forward.{k}"] = {**v, "type": v.get("type", "adjusted")} if isinstance(v, dict) else v
    for i, o in enumerate(u.get("overrides") or []):
        out[f"overrides.{o['key']}"] = {"value": o.get("value"), "type": "assumption", "source": o.get("reason")}
    for book, s in dd.items():
        if not isinstance(s, dict) or "layout" not in s:
            continue
        for tab in ("growth_cases", "rr_cases", "roic_cases"):
            for c, v in (s.get(tab) or {}).items():
                if c != "periods":
                    out[f"user.{book}.{tab}.{c}"] = v
        for c, v in (s.get("margin_cases") or {}).items():
            out[f"user.{book}.margin_cases.{c}"] = v
        out[f"user.{book}.terminal_growth"] = s.get("terminal_growth")
        for k in ("rf", "beta", "market_return", "cost_of_debt", "tax"):
            out[f"user.{book}.wacc.{k}"] = (s.get("wacc") or {}).get(k)
        for k in ("tax", "capex_pct", "da_pct", "nwc_pct", "margin_delta", "growth_delta", "nopat_factor"):
            if k in (s.get("paths") or {}):
                out[f"user.{book}.paths.{k}"] = s["paths"][k]
    return out


def diff_unified(old_dir: Path, new_dir: Path) -> dict:
    fo, fn = _unified_inputs(old_dir), _unified_inputs(new_dir)
    cats = {k: [] for k in ("new_facts", "price_moves", "modelling_corrections", "changed_assumptions", "unchanged_assumptions")}
    for path in sorted(set(fo) | set(fn)):
        o, n = fo.get(path), fn.get(path)
        vo, vn = _val(o), _val(n)
        if o is None or n is None or path in ("main", "cross_check"):
            if vo != vn:
                cats["modelling_corrections"].append({"path": path, "old": vo, "new": vn, "why": "structure or input added/removed"})
            continue
        if vo == vn:
            cats["unchanged_assumptions"].append({"path": path, "value": vn if not isinstance(vn, list) else "(path)"})
            continue
        item = {"path": path, "old": vo if not isinstance(vo, list) else "(path)", "new": vn if not isinstance(vn, list) else "(path)"}
        if path in ("facts.price", "facts.reporting_to_price"):
            cats["price_moves"].append(item)
        elif path.startswith(("facts.", "roll_forward.")):
            cats["new_facts"].append(item)
        else:  # your sheet edits and overrides are judgement changes
            cats["changed_assumptions"].append(item)
    ro, rn = _legacy_upgrade(json.loads((old_dir / "results.json").read_text())), _legacy_upgrade(json.loads((new_dir / "results.json").read_text()))
    out = {"central_5y_eur": [ro["weighted"]["central"]["cagr_5y_eur"], rn["weighted"]["central"]["cagr_5y_eur"]],
           "p_gt_15_5y": [ro["monte_carlo"].get("p_gt_hurdle_5y"), rn["monte_carlo"].get("p_gt_hurdle_5y")],
           "quality": [ro.get("quality_score"), rn.get("quality_score")],
           "value_today": [ro["weighted"]["central"]["value_today"], rn["weighted"]["central"]["value_today"]]}
    return {"old": old_dir.name, "new": new_dir.name, "categories": cats, "output_deltas": out}


def diff_runs(old_dir: Path, new_dir: Path) -> dict:
    if (new_dir / "unified.yaml").exists() and (old_dir / "unified.yaml").exists():
        return diff_unified(old_dir, new_dir)
    old = yaml.safe_load((old_dir / "assumptions.yaml").read_text())
    new = yaml.safe_load((new_dir / "assumptions.yaml").read_text())
    fo, fn = _flatten(old), _flatten(new)
    cats = {k: [] for k in ("new_facts", "price_moves", "modelling_corrections", "changed_assumptions", "unchanged_assumptions")}
    corrections = set()
    cpath = new_dir / "corrections.yaml"
    if cpath.exists():
        corrections = set((yaml.safe_load(cpath.read_text()) or {}).get("paths", []))
    for path in sorted(set(fo) | set(fn)):
        if any(path.endswith(s) or f".{s}" in path for s in IGNORE):
            continue
        o, n = fo.get(path), fn.get(path)
        vo, vn = _val(o), _val(n)
        if vo is None and vn is None:
            continue                       # absent vs null is not a change (fix 2026-12-22, ACME growth_hint None -> None)
        if o is None or n is None:
            cats["modelling_corrections"].append({"path": path, "old": vo, "new": vn, "why": "input added/removed"})
            continue
        if vo == vn:
            cats["unchanged_assumptions"].append({"path": path, "value": vn})
            continue
        item = {"path": path, "old": vo, "new": vn}
        if isinstance(n, dict) and n.get("source"):
            item["source"] = n.get("source")
        if path.startswith("market.price") or path.startswith("market.fx"):
            cats["price_moves"].append(item)
        elif path in corrections or path in STRUCTURAL:
            cats["modelling_corrections"].append(item)
        elif isinstance(n, dict) and n.get("type") in ("reported", "consensus") and (
            (o or {}).get("date") != n.get("date") or (o or {}).get("source") != n.get("source")):
            cats["new_facts"].append(item)
        else:
            cats["changed_assumptions"].append(item)
    # output deltas
    out = {}
    for name in ("results.json",):
        po, pn = old_dir / name, new_dir / name
        if po.exists() and pn.exists():
            ro, rn = json.loads(po.read_text()), json.loads(pn.read_text())
            out = {
                "central_5y_eur": [ro["weighted"]["central"]["cagr_5y_eur"], rn["weighted"]["central"]["cagr_5y_eur"]],
                "p_gt_15_5y": [ro["monte_carlo"].get("p_gt_hurdle_5y"), rn["monte_carlo"].get("p_gt_hurdle_5y")],
                "quality": [ro.get("quality_score"), rn.get("quality_score")],
            }
    return {"old": old_dir.name, "new": new_dir.name, "categories": cats, "output_deltas": out}


def render_changelog(d: dict) -> str:
    L = [f"## Change log {d['old']} → {d['new']}"]
    titles = {"new_facts": "New facts", "price_moves": "Price moves", "modelling_corrections": "Modelling corrections",
              "changed_assumptions": "Changed assumptions", "unchanged_assumptions": "Unchanged assumptions"}
    for k, t in titles.items():
        items = d["categories"][k]
        L.append(f"\n### {t} ({len(items)})")
        if k == "unchanged_assumptions":
            L.append(", ".join(i["path"] for i in items) or "—")
            continue
        for i in items:
            L.append(f"- `{i['path']}`: {i.get('old')} → {i.get('new')}" + (f" ({i['source']})" if i.get("source") else ""))
        if not items:
            L.append("—")
    if d["output_deltas"]:
        L.append("\n### Output deltas")
        for k, (o, n) in d["output_deltas"].items():
            L.append(f"- {k}: {o} → {n}")
    return "\n".join(L) + "\n"

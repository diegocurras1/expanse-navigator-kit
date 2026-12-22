"""Export, part 2 (Session B, 2026-12-22): fields and files the Navigator (new look) needs for traceability, and the pages
it had not ported yet. Called from export.build(). Numbers are copied from engine outputs only; nothing here values a company.

Per name (added to names/<T>.json):
    verdict          the structured verdict (verdict.yaml) without private_note: status, action, business, why_for, why_against,
                     implied, gate, changes, as_of
    verdict_context  price and weight at the time the written verdict was dated (price of the latest run on or before that
                     date; weight of the holdings snapshot in force), today's values, and whether the verdict predates the
                     latest run (behind_run)
    price_info       price_date (the market date of the price used by the latest run), price_basis (market | ipo_recent),
                     listed_since when known
    changes          the latest change log entry (companies/<T>/changelog.md): run pair and the five categories, counts and
                     up to 5 items each (unchanged assumptions: count only)
    buy_distance     price / buy price − 1 from the decision view (negative = below the buy price)
    quality_stale    true when the latest model run is more than 14 days after the quality score date
    xlsx             file name of the latest unified model workbook copied into xlsx/ (when there is one)

Files:
    performance.json   portfolio vs S&P 500 TR and Nasdaq-100 (portfolio/perf.json); names no longer held fold into "Other"
    builds.json        current weights next to the reference builds: stats, sleeves, per-name weights
    models.json        one row per researched name: method, views (5y, long-run, value), spread, run date
    quality.json       per name: quality score, scored date, the nine factor scores (no evidence text; that is in names/)
    framework.md       the investing framework (frameworks/investing_framework.md), member edition (appendices removed)
    basket_method      in sleeve.json: how the basket odds are computed (text from the engine owner, not the site)
    xlsx/<T>_model.xlsx  the latest unified model workbook per name, with owner names replaced by the alias
"""
from __future__ import annotations

import datetime as dt
import json
import re
import shutil
from pathlib import Path

import yaml

from .io import company_dir, root

STALE_Q_DAYS = 14
KEEP_VERDICT = ("as_of", "status", "action", "business", "why_for", "why_against", "implied", "gate", "changes")
BASKET_METHOD = ("Every combination of the names' scenarios is enumerated (evidence lens). A combination's probability is the product of the "
                 "names' probabilities, so the names are treated as independent; the basket payoff is the weight-averaged payoff. "
                 "'Loses half' = basket payoff below 0.5x today's value by 2036; 'beats 15%/yr' = payoff of at least 1.15^10 (about 4.05x). "
                 "A single name can lose more than half in its bear cases while the basket rarely does, because several names must fail "
                 "together. Independence understates that risk when the names fail for the same reason (a funding drought, an AI-spending reset).")


# ------------------------------------------------------------------ per name

def verdict(t: str) -> dict | None:
    from . import verdict as V
    d = V.load(t)
    if not d:
        return None
    out = {k: d.get(k) for k in KEEP_VERDICT if d.get(k) not in (None, "", [])}
    if "as_of" in out:
        out["as_of"] = str(out["as_of"])
    g = out.get("gate")
    if isinstance(g, dict):
        out["gate"] = {k: str(v) for k, v in g.items() if k in ("event", "date", "monitor") and v}
        if g.get("date_source") and "unverified" in str(g.get("date_source")):
            out["gate"]["date_estimated"] = True
    return out


def _runs(t: str) -> list[tuple[str, dict]]:
    rd = company_dir(t) / "runs"
    if not rd.exists():
        return []
    out = []
    for p in sorted(rd.iterdir()):
        f = p / "results.json"
        if f.exists():
            try:
                out.append((p.name, json.loads(f.read_text())))
            except Exception:  # noqa: BLE001
                continue
    return out


def _snapshots() -> list[tuple[str, dict]]:
    d = root() / "portfolio" / "history"
    out = []
    for p in sorted(d.glob("holdings_*.yaml")) if d.exists() else []:
        try:
            h = yaml.safe_load(p.read_text()) or {}
        except Exception:  # noqa: BLE001
            continue
        out.append((str(h.get("as_of") or p.stem[9:19]), {x["ticker"]: x.get("weight") for x in h.get("positions") or []}))
    return out


def verdict_context(t: str, written: str | None, now_price: float | None, now_weight: float | None, latest_run: str | None) -> dict | None:
    """Price and weight when the written verdict was dated. Price: the latest run dated on or before the verdict (its market
    price and price date). Weight: the holdings snapshot in force on that date (None = not held then). Copied, not computed."""
    if not written:
        return None
    w = str(written)[:10]
    price, pdate, prun = None, None, None
    for name, r in _runs(t):
        if name[:10] <= w and (r.get("market") or {}).get("price") is not None:
            m = r["market"]
            price, pdate, prun = m.get("price"), str(m.get("price_date") or "")[:10] or None, name
    snaps = [s for s in _snapshots() if s[0] <= w]
    weight = snaps[-1][1].get(t) if snaps else None
    snap_date = snaps[-1][0] if snaps else None
    return {"written": w, "price_then": price, "price_date_then": pdate, "run_then": prun, "weight_then": weight, "weights_snapshot_then": snap_date,
            "price_now": now_price, "weight_now": now_weight, "behind_run": bool(latest_run and latest_run[:10] > w),
            "note": "price_then = market price of the latest model run on or before the verdict date; weight_then = holdings snapshot in force then "
                    "(none before the first snapshot, 2026-12-07)"}


def price_info(t: str, u: dict | None, e: dict | None) -> dict:
    m = ((u or {}).get("market") or (e or {}).get("market") or {})
    out = {"price_date": str(m.get("price_date") or "")[:10] or None, "price_basis": "market", "listed_since": None}
    # recently listed names: the holdings note and the facts say so (ANT 2026-11-19, EXMP 2026-06)
    try:
        f = yaml.safe_load((company_dir(t) / "facts.yaml").read_text()) or {}
    except Exception:  # noqa: BLE001
        f = {}
    vf = f.get("variant_facts") or {}
    ipo = vf.get("ipo_price") or {}
    if ipo.get("date"):
        out["listed_since"] = str(ipo.get("date"))
    if not out["listed_since"]:
        try:
            txt = (company_dir(t) / "assumptions.yaml").read_text()
            mm = re.search(r"\blisted (\d{4}-\d{2}-\d{2})", txt) or re.search(r"\bIPO (\d{4}-\d{2}(?:-\d{2})?)", txt)
            if mm:
                out["listed_since"] = mm.group(1)
        except Exception:  # noqa: BLE001
            pass
    if out["listed_since"]:
        try:
            ls = str(out["listed_since"])
            d0 = dt.date.fromisoformat(ls if len(ls) == 10 else ls + "-01")
            if (dt.date.today() - d0).days < 365:
                out["price_basis"] = "ipo_recent"
        except ValueError:
            pass
    return out


def _short(x) -> str:
    if isinstance(x, float):
        return f"{x:,.4g}"
    s = str(x)
    return s if len(s) <= 60 else s[:57] + "..."


# plain words for the change-log paths members see (raw path kept alongside)
PATH_WORDS = [
    (r"^facts\.price$", "Share price"), (r"^facts\.reporting_to_price$", "Currency rate (reporting to price)"),
    (r"^facts\.(cash)$", "Cash"), (r"^facts\.(debt)$", "Debt"), (r"^facts\.shares$", "Share count"), (r"^facts\.other_claims$", "Other claims on equity"),
    (r"^facts\.(\w+)$", "Reported fact: \\1"), (r"^roll_forward\.base_revenue$", "Base-year revenue"), (r"^roll_forward\.(\w+)$", "Roll-forward: \\1"),
    (r"^overrides\.path_tail\.growth$", "Long-run growth fade (years 20–30)"), (r"^overrides\.roll\.margin_y1$", "Year-1 operating margin"),
    (r"^overrides\.path_base\.growth$", "Growth path"), (r"^overrides\.path_base\.margin$", "Margin path"), (r"^overrides\.(.+)$", "Ruling: \\1"),
    (r"^user\.\w+\.growth_cases\.(.+)$", "your growth case: \\1"), (r"^user\.\w+\.margin_cases\.(.+)$", "your margin case: \\1"),
    (r"^user\.\w+\.terminal_growth$", "Terminal growth"), (r"^user\.\w+\.wacc\.(\w+)$", "Discount rate input: \\1"),
    (r"^user\.\w+\.paths\.(\w+)$", "Model path: \\1"), (r"^market\.price.*$", "Share price"), (r"^main$", "Main model"), (r"^cross_check$", "Cross-check model"),
]


def path_words(p: str | None) -> str | None:
    if not p:
        return p
    for rx, w in PATH_WORDS:
        if re.match(rx, p):
            return re.sub(rx, w, p).replace("_", " ")
    return p.replace("_", " ")


def changes(t: str) -> dict | None:
    """What changed in the latest model run: the five-category change log of the last two unified runs (changelog.diff_runs,
    the same classification as `expanse changelog`), computed fresh at export so it always matches the run shown. The
    previous run is the latest one dated before the newest run's day (several reruns on one day count as one)."""
    from .changelog import diff_runs
    rd = company_dir(t) / "runs"
    if not rd.exists():
        return None
    uni = sorted(p for p in rd.iterdir() if p.is_dir() and (p / "results.json").exists() and (p / "unified.yaml").exists())
    if len(uni) < 2:
        return None
    new = uni[-1]
    older = [p for p in uni if p.name[:10] < new.name[:10]] or uni[:-1]
    try:
        d = diff_runs(older[-1], new)
    except Exception:  # noqa: BLE001
        return None
    cats = {}
    for k, xs in (d.get("categories") or {}).items():
        items = [] if k == "unchanged_assumptions" else [
            {"path": x.get("path"), "what": path_words(x.get("path")), "old": _short(x.get("old")), "new": _short(x.get("new")), **({"source": _short(x["source"])} if x.get("source") else {})}
            for x in xs[:5]]
        cats[k] = {"count": len(xs), "items": items}
    od = d.get("output_deltas") or {}
    return {"old_run": d.get("old"), "new_run": d.get("new"), "categories": cats,
            "output_deltas": {k: v for k, v in od.items() if isinstance(v, list) and len(v) == 2}}


def quality_stale(q_as_of: str | None, latest_run: str | None) -> bool | None:
    if not q_as_of or not latest_run:
        return None
    try:
        return (dt.date.fromisoformat(latest_run[:10]) - dt.date.fromisoformat(str(q_as_of)[:10])).days > STALE_Q_DAYS
    except ValueError:
        return None


def buy_distance(price: float | None, buy: float | None) -> float | None:
    if not price or not buy:
        return None
    return price / buy - 1


def copy_xlsx(t: str, out: Path) -> str | None:
    """Latest unified model.xlsx → out/xlsx/<T>_model.xlsx, owner names replaced by the alias (reader._sanitize_xlsx)."""
    rd = company_dir(t) / "runs"
    if not rd.exists():
        return None
    runs = sorted(p for p in rd.iterdir() if "_unified" in p.name and (p / "model.xlsx").exists())
    if not runs:
        return None
    (out / "xlsx").mkdir(exist_ok=True)
    dst = out / "xlsx" / f"{t}_model.xlsx"
    try:
        from .reader import _sanitize_xlsx
        _sanitize_xlsx(runs[-1] / "model.xlsx", dst)
    except Exception:  # noqa: BLE001
        shutil.copy(runs[-1] / "model.xlsx", dst)
    return dst.name


def enrich(t: str, doc: dict, out: Path) -> None:
    """Add the Session-B fields to one names/<T>.json document in place."""
    from .ui import latest_runs
    u, e, un, en = latest_runs(t)
    v = doc["views"]
    latest = max([x for x in (un, en) if x] or [""]) or None
    doc["verdict"] = verdict(t)
    th = doc.get("thesis") or {}
    doc["verdict_context"] = verdict_context(t, th.get("written_verdict_date"), v.get("price"), doc["row"].get("weight"), latest)
    doc["price_info"] = price_info(t, u, e)
    doc["changes"] = changes(t)
    doc["buy_distance"] = buy_distance(v.get("price"), v.get("buy_below"))
    doc["quality_stale"] = quality_stale((doc.get("quality") or {}).get("as_of"), latest)
    doc["xlsx"] = copy_xlsx(t, out)


# ------------------------------------------------------------------ files

def performance(held_only_contrib: bool = True) -> dict | None:
    from .ui_pages import perf_data
    P = perf_data(reader=held_only_contrib)
    if not P:
        return None
    P.pop("reader", None)
    return P


def builds() -> dict | None:
    from .ui_pages import builds_data
    try:
        X = builds_data()
    except Exception:  # noqa: BLE001
        return None
    bs = X.pop("bs")
    keep = ("b5_ex_spec", "bLR_ex_spec", "q", "top5", "top10", "hhi_eff_n", "spec_share", "share_above_hurdle", "largest", "sleeves", "sector_groups", "n")
    X["builds"] = [{"key": k, "name": b["name"], "note": b.get("note"), "turnover": b.get("turnover"),
                    "stats": {s: b["stats"].get(s) for s in keep}} for k, b in zip(X["keys"], bs)]
    return X


def models(D: dict) -> list[dict]:
    from .ui_pages import model_row
    out = []
    for r in D["rows"]:
        if not r.get("researched"):
            continue
        try:
            m = model_row(r)
        except Exception:  # noqa: BLE001
            continue
        out.append({"ticker": m["t"], "name": r.get("name"), "kind": "holding" if r.get("held") else "watchlist", "sleeve": r.get("sleeve"),
                    "method": m["meth"], "engine_variant": m["evar"], "same_method": m["same"],
                    "views": [{"key": k, "label": lab, "cagr_5y_eur": r5, "irr_long_run_eur": lr, "value_per_share": val} for k, lab, r5, lr, val in m["views"]],
                    "blend_5y": m["b5"], "blend_lr": m["bLR"], "spread_like_for_like": m["spread"], "spread_all": m["spread_all"],
                    "run": m["run"], "age_days": m["age"], "speculative": m["spec"],
                    "cases": {k: {f: c.get(f) for f in ("probability", "value_today", "cagr_5y_eur")} for k, c in (m.get("cases") or {}).items()}})
    return out


def quality(D: dict) -> list[dict]:
    from .ui import quality_doc
    out = []
    for r in D["rows"]:
        q = quality_doc(r["ticker"])
        if not q or r["views"].get("q") is None:
            continue
        out.append({"ticker": r["ticker"], "name": r.get("name"), "kind": "holding" if r.get("held") else "watchlist", "sleeve": r.get("sleeve"),
                    "weight": r.get("weight") if r.get("held") else None, "quality": r["views"]["q"], "as_of": str(q.get("as_of")),
                    "moat_trend": q.get("moat_trend"), "blend_5y": r["views"].get("b5"),
                    "factors": {f: (x or {}).get("score") for f, x in (q.get("factors") or {}).items()}})
    return out


def framework() -> str | None:
    fp = root() / "frameworks" / "investing_framework.md"
    if not fp.exists():
        return None
    txt = fp.read_text()
    # member edition, same cuts as the current Navigator (ui.build_framework, READER)
    txt = re.sub(r"(?m)^\*Source:.*\*\s*$", "", txt)
    txt = re.split(r"(?m)^## Appendix A", txt)[0]
    txt = re.sub(r"(?m)^- \[Appendix [AB].*$", "", txt)
    txt = re.sub(r"> \*\*What this document is\.\*\*.*?(?=\n\n\*\*Contents)", "> A plain-language summary of the investing framework behind every number in this edition.", txt, flags=re.S)
    return txt


def write_files(out: Path, extra: dict) -> None:
    """Write the page files; each one is optional (a failure is recorded in index.files, never blocks the export)."""
    from . import ui
    from .export import _clean
    D = None
    try:
        D = ui.collect()
    except Exception as ex:  # noqa: BLE001
        extra["collect"] = f"error: {ex}"[:160]
    jobs = [("performance.json", lambda: performance()), ("builds.json", builds)]
    if D is not None:
        jobs += [("models.json", lambda: {"as_of": str(dt.date.today()), "rows": models(D)}),
                 ("quality.json", lambda: {"as_of": str(dt.date.today()), "rows": quality(D)})]
    for fname, fn in jobs:
        try:
            d = fn()
            if d is None:
                continue
            (out / fname).write_text(json.dumps(_clean(d), indent=1, default=str))
            extra[fname.split(".")[0]] = fname
        except Exception as ex:  # noqa: BLE001
            extra[fname.split(".")[0]] = f"error: {ex}"[:160]
    fw = framework()
    if fw:
        (out / "framework.md").write_text(fw)
        extra["framework"] = "framework.md"

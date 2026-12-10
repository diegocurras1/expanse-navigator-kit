"""Thesis-break monitors: structured test specs and status classification (the user 2026-12-07).

Purpose: each name carries pre-written falsification tests ("the thesis is wrong if X by date Y"). The decision rules
allow a switch / exit only when one has failed. This module decides, for every test, whether the latest reading says
anything about it, and how strongly.

Structured spec per indicator (`test:` block in monitors.yaml; derived automatically from the text when missing):
  period:   quarter | ltm | fy | event            what kind of number the threshold is about
  rule:     single | consecutive_2 | level_by_date how many readings must fail
  due:      YYYY-MM-DD                            when the test becomes conclusive (earliest)
  strict:   true                                  breaks only when strictly past the line ('<' / '>')
  unclear:  reason                                derivation was not certain -> review at the next earnings

Statuses:
  on_track        reading at or better than the support line
  neutral         between the support and break lines
  watch           early warning: past (or within 1/3 of the gap to) the break line but not conclusive yet
                  (one of two required quarters, a partial period, before the due date, on the line itself)
  break_signal    conclusive failure: same period type, strictly past the line, all required readings, test due.
                  Shown as "break signal: confirm at earnings"; the thesis status changes only when the user confirms.
  not_comparable  the reading's period differs from the test's period (e.g. a quarter vs a full-year line)
  not_measured    no reading yet
"""
from __future__ import annotations

import datetime as dt
import re

STATUS_LABEL = {"break_signal": "Break signal", "watch": "Watch", "neutral": "Neutral", "on_track": "On track",
                "not_comparable": "Not comparable", "not_measured": "Not measured"}
STATUS_CLS = {"break_signal": "b", "watch": "w", "neutral": "", "on_track": "g", "not_comparable": "mut", "not_measured": "mut"}
ORDER = {"break_signal": 0, "watch": 1, "neutral": 2, "not_comparable": 3, "not_measured": 4, "on_track": 5}


def _txt(i: dict) -> str:
    return " ".join(str(i.get(k) or "") for k in ("name", "metric", "note", "source", "breaks_text", "supports_text"))


def period_of_reading(lp) -> str | None:
    s = str(lp or "").upper().replace(" ", "-")
    if not s or s == "NONE":
        return None
    if s.startswith(("LTM", "TTM")):
        return "ltm"
    if re.match(r"^(9M|H1|H2|6M|1H|2H)", s) or "9M" in s:
        return "partial"
    if re.match(r"^Q[1-4]", s):
        return "quarter"
    if s.startswith("FY") or re.fullmatch(r"20\d\d", s):
        return "fy"
    if re.match(r"^20\d\d-\d\d-\d\d$", s):
        return "event"
    return None


def _year_end_due(y: int) -> str:
    return f"{y + 1}-02-28"            # FY results for calendar year y are out by ~end-Feb y+1


def derive_spec(i: dict) -> dict:
    """Best-effort structured spec from the indicator's text. Never invents a break: unclear -> flagged."""
    t = _txt(i)
    tu = t.upper()
    nm = str(i.get("name") or "").upper() + " " + str(i.get("metric") or "").upper()
    spec: dict = {}
    unclear = []
    # period type: the indicator's own name / metric decides first; notes and sources only as a fallback
    fy_pat = r"\bFY\s?'?(20)?\d\d\b|\(FY\)|, FY\)|\bFY\)|FULL[- ]YEAR|\(ANNUAL|\bANNUAL\b|\bFY\b"
    q_pat = r"\b(QUARTER|QUARTERLY|Q/Q|QOQ)\b|\(QUARTER\)|PER QUARTER"
    ltm_pat = r"\b(TTM|LTM|TRAILING)\b"
    if re.search(ltm_pat, nm):
        spec["period"] = "ltm"
    elif re.search(fy_pat, nm):
        spec["period"] = "fy"
    elif re.search(q_pat, nm):
        spec["period"] = "quarter"
    elif re.search(q_pat, tu) or "CONSECUTIVE QUARTERS" in tu:
        spec["period"] = "quarter"
    elif re.search(r"\b(TTM|LTM|TRAILING)\b", tu):
        spec["period"] = "ltm"
    elif re.search(r"\bFY\s?'?(20)?\d\d\b|\(FY\)|FULL[- ]YEAR|ANNUAL|\bFY\b", tu):
        spec["period"] = "fy"
    elif re.search(r"\b(NAMED|APPOINT|APPROV|RULING|LAUNCH|ANNOUNCE|CEO)\b", tu):
        spec["period"] = "event"
    else:
        lp = period_of_reading(i.get("last_period"))
        if lp in ("quarter", "ltm", "fy"):
            spec["period"] = lp
            unclear.append("period type taken from the latest reading")
        else:
            spec["period"] = "quarter"
            unclear.append("period type not stated")
    # rule
    if re.search(r"(2|TWO)\s+CONSECUTIVE|FOR\s+2\s+(QUARTERS|CONSECUTIVE)|2\s+QUARTERS|TWO QUARTERS|TWO-STRIKE|2 SEQUENTIAL|2 CONSECUTIVE", tu):
        spec["rule"] = "consecutive_2"
    elif spec["period"] == "event" or re.search(r"\bBY\s+20\d\d-\d\d-\d\d", tu):
        spec["rule"] = "level_by_date"
    else:
        spec["rule"] = "single"
    # due date
    due = str(i.get("visible_by") or "")
    m = re.search(r"\bBY\s+(20\d\d-\d\d-\d\d)", tu)
    if m:
        due = max(due, m.group(1)) if due else m.group(1)
    if not due:
        ys = [2000 + int(x[-2:]) for x in re.findall(r"\bFY\s?'?((?:20)?\d\d)\b", tu)]
        qs = re.findall(r"\bQ([1-4])[\s'\-]?((?:20)?\d\d)\b", tu)
        cands = []
        if ys:
            cands.append(_year_end_due(max(ys)))
        for q, y in qs:
            y = 2000 + int(y[-2:])
            cands.append(f"{y + (1 if q == '4' else 0)}-{['05', '08', '11', '02'][int(q) - 1]}-15")
        if cands:
            due = min(cands)            # 'below 6.5% in Q4'26, or FY27 below 7%': the first test date counts
    spec["due"] = due or None
    if not due and spec["period"] in ("fy", "event"):
        unclear.append("no test date")
    # strictness: '<' / '>' / 'below' / 'above' (default strict)
    bt = str(i.get("breaks_text") or i.get("note") or "")
    spec["strict"] = not bool(re.search(r"[≤≥]|<=|>=|or (below|above|less|more)", bt))
    if unclear:
        spec["unclear"] = "; ".join(unclear)
    return spec


def _num(x):
    return x if isinstance(x, (int, float)) and not isinstance(x, bool) else None


def classify(i: dict, today: str | None = None, prev: dict | None = None) -> dict:
    """Status + plain-language reason for one indicator."""
    today = today or str(dt.date.today())
    stored = i.get("test") or {}
    spec = {**derive_spec(i), **stored}
    if stored and "unclear" not in stored and stored.get("period"):
        spec.pop("unclear", None)          # a reviewed spec (no 'unclear' key) is authoritative
    last, sup, brk = _num(i.get("last")), _num(i.get("supports")), _num(i.get("breaks"))
    hib = (i.get("direction") or "higher_is_better") == "higher_is_better"
    out = {"spec": spec, "status": "not_measured", "reason": "no reading yet: the earnings review fills it", "dist": None}
    if last is None:
        if i.get("last") not in (None, ""):
            out.update(status="neutral", reason=f"qualitative reading: {i.get('last')}")
        return out
    if brk is None:
        out.update(status="neutral", reason="no numeric break line")
        return out
    rp = period_of_reading(i.get("last_period"))
    tp = spec.get("period")
    comparable = (rp is None or rp == tp or (tp == "fy" and rp == "fy") or (tp == "ltm" and rp in ("ltm", "fy"))
                  or (tp == "event" and rp in ("event", None)) or (tp == "quarter" and rp == "quarter"))
    # level-type thresholds (FY totals) against partial / quarterly readings are not comparable
    def past(x, line, strict):
        return (x < line if strict else x <= line) if hib else (x > line if strict else x >= line)
    def better(x, line):
        return x >= line if hib else x <= line
    gap = abs((sup if sup is not None else brk) - brk) or abs(brk) * 0.1 or 1.0
    dist = ((last - brk) if hib else (brk - last)) / gap        # >0 safe side; <0 past the line
    out["dist"] = dist
    if not comparable:
        out.update(status="not_comparable",
                   reason=f"{rp} reading ({i.get('last_period')}) vs a {tp} test: not comparable"
                          + (f"; test due {spec.get('due')}" if spec.get("due") else ""))
        return out
    due_passed = not spec.get("due") or spec["due"] <= today
    strict = spec.get("strict", True)
    if spec.get("period") == "event" and spec.get("due") and not due_passed and not (sup is not None and better(last, sup)):
        out.update(status="watch", reason=f"not happened yet; the test is due {spec['due']}")
        return out
    if sup is not None and better(last, sup):
        out.update(status="on_track", reason="at or better than the support line")
        return out
    if past(last, brk, strict):
        if not due_passed:
            out.update(status="watch", reason=f"past the break line, but the test is due {spec['due']}: early warning")
        elif spec.get("rule") == "consecutive_2" and not (prev and past(prev.get("last"), brk, strict)):
            out.update(status="watch", reason="past the break line in one period; the test needs two in a row")
        elif spec.get("unclear"):
            out.update(status="watch", reason=f"past the break line, but the test spec is unclear ({spec['unclear']}): confirm at earnings")
        else:
            out.update(status="break_signal", reason="test due and failed: confirm at the earnings review")
        return out
    if spec.get("period") == "event" and spec.get("due") and not due_passed:
        out.update(status="watch", reason=f"event not yet happened; the test is due {spec['due']}")
        return out
    if last == brk:
        out.update(status="watch", reason="exactly on the break line (the test breaks only beyond it)")
        return out
    if dist < 1 / 3:
        out.update(status="watch", reason="within a third of the gap to the break line")
        return out
    out.update(status="neutral", reason="between the support and break lines")
    return out

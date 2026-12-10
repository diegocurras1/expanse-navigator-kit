"""Display name (2026-12-10): every text the system SHOWS (dashboard, reports, workbooks) uses settings.yaml display_name
instead of the owner's first name (owner_first_name). Internal lowercase identifiers are untouched."""
from __future__ import annotations

import re

def _cfg():
    try:
        from .settings import get
        g = get()
        return g["display_name"] or "You", g["owner_first_name"]
    except Exception:  # noqa: BLE001
        return "You", None


ALIAS, _OWNER = _cfg()
# internal text may still use the owner's first name (settings: owner_first_name); replaced by display_name on output
_OWNERS = [_OWNER] if _OWNER else []
_POSS = re.compile(r"\b(?:" + "|".join(map(re.escape, _OWNERS)) + r")(?:'s|’s)") if _OWNERS else re.compile(r"(?!x)x")
_NAME = re.compile(r"\b(?:" + "|".join(map(re.escape, _OWNERS)) + r")\b") if _OWNERS else re.compile(r"(?!x)x")


APP = "Expanse Navigator"            # product name (was "Expanse Navigator" until 2026-12-10)


def display(s: str) -> str:
    """Replace the owner's name with the alias (possessive -> You') and the old product name with the new one."""
    if not isinstance(s, str):
        return s
    if "Expanse Navigator" in s or "expanse-flow-" in s:
        s = s.replace("Expanse Navigator", APP).replace("expanse-flow-", "expanse-navigator-")
    if not _NAME.search(s):
        return s
    poss = ALIAS + ("'" if ALIAS.endswith("s") else "'s")
    if ALIAS == "You":
        poss = "Your"
    return _NAME.sub(ALIAS, _POSS.sub(poss, s))


def workbook(wb) -> None:
    """Apply the alias to every string cell and sheet title of an openpyxl workbook, in place."""
    for ws in wb.worksheets:
        ws.title = display(ws.title)
        for row in ws.iter_rows():
            for c in row:
                if isinstance(c.value, str) and (_NAME.search(c.value) or "Expanse Navigator" in c.value):
                    c.value = display(c.value)

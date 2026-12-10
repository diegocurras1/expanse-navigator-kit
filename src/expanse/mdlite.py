"""Minimal, dependency-free Markdown → HTML for Expanse reports (headings, tables, lists, bold/italic, code, links,
blockquotes, horizontal rules). Good enough for the agents' output; anything unknown is escaped and kept as text."""
from __future__ import annotations

import html
import re


def _inline(s: str) -> str:
    s = html.escape(s, quote=False)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<![\w*])\*([^*\n]+)\*(?!\w)", r"<em>\1</em>", s)
    s = re.sub(r"(?<![\w_])_([^_\n]+)_(?!\w)", r"<em>\1</em>", s)
    s = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", r'<a href="\2">\1</a>', s)
    return s


def md_to_html(text: str) -> str:
    lines = text.splitlines()
    out: list[str] = []
    i = 0
    list_stack: list[tuple[str, int]] = []

    def close_lists(to: int = 0):
        while len(list_stack) > to:
            tag, _ = list_stack.pop()
            out.append(f"</{tag}>")

    while i < len(lines):
        ln = lines[i]
        s = ln.rstrip()
        if not s.strip():
            close_lists()
            i += 1
            continue
        if s.startswith("```"):
            close_lists()
            buf = []
            i += 1
            while i < len(lines) and not lines[i].startswith("```"):
                buf.append(html.escape(lines[i]))
                i += 1
            out.append("<pre><code>" + "\n".join(buf) + "</code></pre>")
            i += 1
            continue
        m = re.match(r"^(#{1,6})\s+(.*)$", s)
        if m:
            close_lists()
            n = len(m.group(1))
            txt = m.group(2)
            slug = re.sub(r"[^a-z0-9]+", "-", txt.lower()).strip("-")[:60]
            out.append(f'<h{n} id="{slug}">{_inline(txt)}</h{n}>')
            i += 1
            continue
        if re.match(r"^(-{3,}|\*{3,}|_{3,})$", s.strip()):
            close_lists()
            out.append("<hr>")
            i += 1
            continue
        if s.lstrip().startswith("|") and i + 1 < len(lines) and re.match(r"^\s*\|?\s*:?-{2,}", lines[i + 1]):
            close_lists()
            head = [c.strip() for c in s.strip().strip("|").split("|")]
            i += 2
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            t = ['<div class="tw"><table><thead><tr>' + "".join(f"<th>{_inline(h)}</th>" for h in head) + "</tr></thead><tbody>"]
            for r in rows:
                t.append("<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in r) + "</tr>")
            t.append("</tbody></table></div>")
            out.append("".join(t))
            continue
        if s.startswith(">"):
            close_lists()
            buf = []
            while i < len(lines) and lines[i].startswith(">"):
                buf.append(lines[i].lstrip(">").strip())
                i += 1
            out.append("<blockquote>" + _inline(" ".join(buf)) + "</blockquote>")
            continue
        m = re.match(r"^(\s*)([-*+]|\d+[.)])\s+(.*)$", ln)
        if m:
            indent = len(m.group(1).expandtabs(4))
            tag = "ol" if m.group(2)[0].isdigit() else "ul"
            while list_stack and list_stack[-1][1] > indent:
                out.append(f"</{list_stack.pop()[0]}>")
            if not list_stack or list_stack[-1][1] < indent:
                out.append(f"<{tag}>")
                list_stack.append((tag, indent))
            item = m.group(3)
            # continuation lines
            j = i + 1
            while j < len(lines) and lines[j].strip() and not re.match(r"^\s*([-*+]|\d+[.)])\s+", lines[j]) \
                    and not lines[j].lstrip().startswith(("|", "#", ">")) and lines[j].startswith(" "):
                item += " " + lines[j].strip()
                j += 1
            out.append(f"<li>{_inline(item)}</li>")
            i = j
            continue
        close_lists()
        buf = [s.strip()]
        i += 1
        while i < len(lines) and lines[i].strip() and not re.match(r"^(#{1,6}\s|\s*([-*+]|\d+[.)])\s|\s*\||>|```)", lines[i]):
            buf.append(lines[i].strip())
            i += 1
        out.append("<p>" + _inline(" ".join(buf)) + "</p>")
    close_lists()
    return "\n".join(out)

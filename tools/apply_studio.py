#!/usr/bin/env python3
"""Turn mari.im studio blocks (a JSON dump of the artifact db) into site files.

Usage: python3 tools/apply_studio.py items.json [--write]
Without --write it only reports what would change.
"""
import io, json, os, sys, difflib

def _unquote(v):
    v = v.strip()
    if len(v) > 1 and v[0] in "\"'" and v[-1] == v[0]:
        return v[1:-1].replace("''", "'")
    return v

def yaml_str(s):
    s = "" if s is None else str(s)
    if any(c in s for c in ':#{}[]&*!|>%@`') or s != s.strip():
        return "'" + s.replace("'", "''") + "'"
    if '"' in s:
        return "'" + s.replace("'", "''") + "'"
    if "'" in s:
        return '"' + s + '"'
    return s

def esc(t):
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

def inline(t, as_html):
    """Markdown emphasis/links -> HTML. Liquid tags pass through untouched."""
    if not as_html:
        return t
    import re
    t = esc(t)
    t = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', t)
    t = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", t)
    return t

def block_out(b, as_html):
    """Render one block. HTML for .html targets (Jekyll runs no Markdown there),
    Markdown for .md targets."""
    t = b.get("type")
    txt = (b.get("text") or "").strip()
    if t == "html":    return (b.get("html") or "").strip()
    if t == "image":
        return '<figure><img src="%s" alt="%s" /></figure>' % (b.get("src", ""), b.get("alt", ""))
    if t == "divider": return "<hr/>" if as_html else "---"
    if t == "paragraph":
        return "<p>%s</p>" % inline(txt, True) if as_html else txt
    if t == "heading":
        lvl = 3 if b.get("level") == 3 else 2
        return "<h%d>%s</h%d>" % (lvl, inline(txt, True), lvl) if as_html \
               else ("### " if lvl == 3 else "## ") + txt
    if t == "label":
        return "<p><strong>%s</strong></p>" % inline(txt, True) if as_html else "**" + txt + "**"
    if t == "quote":
        if as_html:
            return "<blockquote><p>%s</p></blockquote>" % inline(txt, True)
        return "\n".join("> " + l for l in txt.split("\n") if l.strip())
    if t == "list":
        its = [x.strip() for x in (b.get("items") or []) if x.strip()]
        if as_html:
            tag = "ol" if b.get("ordered") else "ul"
            return "<%s>\n%s\n</%s>" % (tag,
                   "\n".join("<li>%s</li>" % inline(x, True) for x in its), tag)
        return "\n".join(("%d. " % (i + 1) if b.get("ordered") else "- ") + x
                         for i, x in enumerate(its))
    return ""

def render(it):
    k = it.get("kind")
    if k == "gallery":
        L = ["---", "layout: gallery", "title: " + (it.get("title") or ""),
             "order: %s" % it.get("order", 1), "cover: " + (it.get("cover") or ""), "images:"]
        for im in it.get("images") or []:
            if not im.get("src"): continue
            L.append("  - src: " + im["src"])
            if im.get("alt"): L.append('    alt: "%s"' % im["alt"].replace('"', "'"))
        L.append("---")
        return "\n".join(L) + "\n"

    as_html = str(it.get("path", "")).endswith(".html")
    raw = it.get("titleRaw")
    title_line = raw if raw and _unquote(raw) == (it.get("title") or "") else yaml_str(it.get("title"))
    fm = ["---", "layout: " + ("post" if k == "post" else (it.get("layout") or "page")),
          "title: " + title_line]
    if k == "post":
        fm.append("date: " + (it.get("datetime") or ((it.get("date") or "") + " 12:00:00 +0000")))
        if it.get("category"): fm.append("categories: " + it["category"])
    else:
        if it.get("permalink") and it["permalink"] != "/":
            fm.append("permalink: " + it["permalink"])
        if it.get("heading"): fm.append("heading: " + it["heading"])
    fm.append("---")
    body = "\n".join(x for x in (block_out(b, as_html) for b in it.get("blocks") or []) if x) \
           if as_html else \
           "\n" + "\n\n".join(x for x in (block_out(b, False) for b in it.get("blocks") or []) if x)
    return "\n".join(fm) + "\n" + body + "\n"

def main():
    items = json.load(io.open(sys.argv[1], encoding="utf-8"))
    items = [o["data"] if "data" in o else o for o in items]
    write = "--write" in sys.argv
    changed = 0
    for it in items:
        path = it.get("path")
        if not path or it.get("kind") == "site" or it.get("bodyLoaded") is False:
            continue
        new = render(it)
        old = io.open(path, encoding="utf-8").read() if os.path.exists(path) else ""
        if old == new:
            print("   same  %s" % path); continue
        changed += 1
        print("CHANGED  %s" % path)
        for l in list(difflib.unified_diff(old.splitlines(), new.splitlines(),
                      "live", "studio", lineterm=""))[:40]:
            print("         " + l)
        if write:
            io.open(path, "w", encoding="utf-8").write(new)
    print("\n%d file(s) would change." % changed if not write else "\n%d file(s) written." % changed)

if __name__ == "__main__":
    main()

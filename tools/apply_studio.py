#!/usr/bin/env python3
"""Write mari.im studio documents back into the site's files.

Usage: python3 tools/apply_studio.py items.json [--write]
Without --write it only reports what would change.
"""
import difflib, io, json, os, re, sys


def _unquote(v):
    v = v.strip()
    if len(v) > 1 and v[0] in "\"'" and v[-1] == v[0]:
        return v[1:-1].replace("''", "'")
    return v


def yaml_str(s):
    """Plain scalar when that is unambiguous, single-quoted otherwise."""
    s = "" if s is None else str(s)
    plain = (s and s == s.strip() and s[0].isalpha()
             and not any(c in s for c in ":#{}[]&*!|>%@`\"'\\")
             and s.lower() not in ("true", "false", "yes", "no", "on", "off", "null"))
    return s if plain else "'" + s.replace("'", "''") + "'"


def esc(t):
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def inline(t):
    """Markdown emphasis and links -> HTML. Liquid tags pass through untouched."""
    t = esc(t)
    t = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', t)
    t = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", t)
    return re.sub(r"(^|[^*])\*([^*]+)\*(?!\*)", r"\1<em>\2</em>", t)


def block_out(b, as_html):
    """One block as HTML (.html files, where Jekyll runs no Markdown) or Markdown."""
    t = b.get("type")
    txt = (b.get("text") or "").strip()
    if t == "html":
        return (b.get("html") or "").strip()
    if t == "image":
        return '<figure><img src="%s" alt="%s" /></figure>' % (
            b.get("src", ""), b.get("alt", "").replace('"', "&quot;"))
    if t == "divider":
        return "<hr/>" if as_html else "---"
    if t == "list":
        its = [x.strip() for x in (b.get("items") or []) if x.strip()]
        if not its:
            return ""
        if as_html:
            tag = "ol" if b.get("ordered") else "ul"
            return "<%s>\n%s\n</%s>" % (tag, "\n".join("<li>%s</li>" % inline(x) for x in its), tag)
        return "\n".join(("%d. " % (i + 1) if b.get("ordered") else "- ") + x for i, x in enumerate(its))
    if not txt:
        return ""
    if t == "paragraph":
        # a blank line inside the block starts a new paragraph, as it does in Markdown
        return "\n".join("<p>%s</p>" % inline(x.strip()) for x in re.split(r"\n\s*\n", txt)) if as_html else txt
    if t == "heading":
        n = 3 if b.get("level") == 3 else 2
        return "<h%d>%s</h%d>" % (n, inline(txt), n) if as_html else "#" * n + " " + txt
    if t == "label":
        return "<p><strong>%s</strong></p>" % inline(txt) if as_html else "**" + txt + "**"
    if t == "quote":
        if as_html:
            return "<blockquote><p>%s</p></blockquote>" % inline(txt)
        return "\n".join("> " + l for l in txt.split("\n") if l.strip())
    return ""


def target_path(it):
    """Existing items carry their path; ones created in the editor derive it."""
    if it.get("path"):
        return it["path"]
    if it.get("kind") == "post":
        return "_posts/%s-%s.md" % (it.get("date") or "", it.get("slug") or "untitled")
    if it.get("kind") == "page":
        return ((it.get("permalink") or "").strip("/").replace("/", "-") or "untitled") + ".html"
    return ""


def render(it):
    k = it.get("kind")
    if k == "gallery":
        L = ["---", "layout: gallery", "title: " + yaml_str(it.get("title")),
             "order: %s" % it.get("order", 1), "cover: " + (it.get("cover") or ""), "images:"]
        for im in it.get("images") or []:
            if not im.get("src"):
                continue
            L.append("  - src: " + im["src"])
            if im.get("alt"):
                L.append('    alt: "%s"' % im["alt"].replace('"', "'"))
        return "\n".join(L + ["---"]) + "\n"

    as_html = target_path(it).endswith(".html")
    raw, title = it.get("titleRaw"), it.get("title") or ""
    fm = ["---", "layout: " + ("post" if k == "post" else (it.get("layout") or "page")),
          "title: " + (raw if raw and _unquote(raw) == title else yaml_str(title))]
    if k == "post":
        day, full = it.get("date") or "", it.get("datetime") or ""
        fm.append("date: " + (full if full and full.startswith(day) else day + " 12:00:00 +0000"))
        if it.get("category"):
            fm.append("categories: " + it["category"])
    else:
        if it.get("permalink") and it["permalink"] != "/":
            fm.append("permalink: " + it["permalink"])
        if it.get("heading"):
            fm.append("heading: " + yaml_str(it["heading"]))
    fm.append("---")
    parts = [x for x in (block_out(b, as_html) for b in it.get("blocks") or []) if x]
    if not parts:
        return "\n".join(fm) + "\n"
    return "\n".join(fm) + "\n" + ("\n".join(parts) if as_html else "\n" + "\n\n".join(parts)) + "\n"


def read(p):
    return io.open(p, encoding="utf-8").read() if os.path.exists(p) else ""


def outputs(it):
    """[(path, new text)] for one document."""
    if it.get("kind") != "site":
        return [(target_path(it), render(it))]
    put = lambda pat, val, text: re.sub(pat, lambda m: m.group(1) + val + (m.group(2) if m.lastindex > 1 else ""), text, count=1)
    cfg = read("_config.yml")
    for key, field in (("title", "siteTitle"), ("tagline", "tagline")):
        old = re.search(r"(?m)^%s:[ ]*(.*)$" % key, cfg).group(1)
        if _unquote(old) != it.get(field):
            cfg = put(r"(?m)^(%s:[ ]*).*$" % key, yaml_str(it.get(field)), cfg)
    nav = "".join("- title: %s\n  url: %s\n" % (yaml_str(n["title"]), n["url"])
                  for n in it.get("nav") or [] if n.get("title") and n.get("url"))
    foot = put(r'(?s)(class="footer-easter">).*?(</p>)', esc(it.get("footerLine") or ""), read("_includes/footer.html"))
    return [("_config.yml", cfg), ("_data/navigation.yml", nav), ("_includes/footer.html", foot)]


def main():
    items = json.load(io.open(sys.argv[1], encoding="utf-8"))
    write, changed = "--write" in sys.argv, 0
    for it in (o.get("data", o) for o in items):
        if it.get("path") and it.get("kind") == "post" and \
           os.path.basename(it["path"]).rsplit(".", 1)[0] != "%s-%s" % (it.get("date"), it.get("slug")):
            print("NOTE     date or slug changed: rename %s by hand (this changes its URL)" % it["path"])
        for path, new in outputs(it):
            old = read(path)
            if old == new:
                print("   same  " + path)
                continue
            changed += 1
            print(("CHANGED  " if old else "NEW      ") + path)
            for l in difflib.unified_diff(old.splitlines(), new.splitlines(), "live", "studio", lineterm="", n=1):
                print("         " + l)
            if write:
                io.open(path, "w", encoding="utf-8").write(new)
    print("\n%d file(s) %s." % (changed, "written" if write else "would change"))


if __name__ == "__main__":
    main()

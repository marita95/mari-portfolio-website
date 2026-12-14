#!/usr/bin/env python3
"""Read the site and emit mari.im studio documents as JSON (db_write ops).

Round-trip contract:  dump_studio.py > items.json ; apply_studio.py items.json
should report every file unchanged.
"""
import io, os, re, glob, json, sys, html as H
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apply_studio import block_out

_n = [0]
def uid(p="s"):
    _n[0] += 1
    return "%s%03d" % (p, _n[0])

def split_fm(t):
    m = re.match(r"^---\n(.*?)\n---\n?(.*)$", t, re.S)
    return (m.group(1), m.group(2)) if m else ("", t)

def fm_raw(fm, k):
    m = re.search(r"(?m)^%s:\s*(.*)$" % k, fm)
    return m.group(1).strip() if m else ""

def fm_get(fm, k):
    m = re.search(r"(?m)^%s:\s*(.*)$" % k, fm)
    if not m: return ""
    v = m.group(1).strip()
    if len(v) > 1 and v[0] in "\"'" and v[-1] == v[0]:
        v = v[1:-1].replace("''", "'")
    return v

def md_inline(s):
    s = re.sub(r'<a [^>]*href="([^"]*)"[^>]*>(.*?)</a>',
               lambda m: "[%s](%s)" % (m.group(2), m.group(1)), s, flags=re.S)
    s = re.sub(r"</?strong>", "**", s)
    s = re.sub(r"</?em>", "*", s)
    return H.unescape(re.sub(r"<[^>]+>", "", s))

def html_blocks(body):
    """Split a hand-written .html body into blocks, keeping anything with Liquid
    (or anything unrecognised) as a verbatim raw block so nothing is lost."""
    blocks, pos = [], 0
    pat = re.compile(r"<(figure|p|ul|ol)\b[^>]*>.*?</\1>|<hr\s*/?>", re.S)
    for m in pat.finditer(body):
        gap = body[pos:m.start()].strip()
        if gap:
            blocks.append({"id": uid("b"), "type": "html", "html": gap})
        chunk = m.group(0); pos = m.end()
        tag = (m.group(1) or "hr").lower()
        if "{%" in chunk or "{{" in chunk and tag in ("ul", "ol"):
            blocks.append({"id": uid("b"), "type": "html", "html": chunk}); continue
        if tag == "hr":
            blocks.append({"id": uid("b"), "type": "divider"})
        elif tag == "figure":
            im = re.search(r'<img[^>]*src="([^"]*)"[^>]*?(?:alt="([^"]*)")?[^>]*/?>', chunk)
            blocks.append({"id": uid("b"), "type": "image",
                           "src": im.group(1) if im else "", "alt": (im.group(2) or "") if im else ""})
        elif tag in ("ul", "ol"):
            its = [re.sub(r"\s+", " ", md_inline(x)).strip()
                   for x in re.findall(r"<li>(.*?)</li>", chunk, re.S)]
            blocks.append({"id": uid("b"), "type": "list", "ordered": tag == "ol", "items": its})
        else:
            inner = re.match(r"<p\b[^>]*>(.*)</p>$", chunk, re.S).group(1).strip()
            only = re.match(r"^<strong>(.*?)</strong>$", inner, re.S)
            if only:
                blocks.append({"id": uid("b"), "type": "label",
                               "text": re.sub(r"<[^>]+>", "", only.group(1)).strip()})
            else:
                blocks.append({"id": uid("b"), "type": "paragraph",
                               "text": re.sub(r"\s+", " ", md_inline(inner)).strip()})
    tail = body[pos:].strip()
    if tail:
        blocks.append({"id": uid("b"), "type": "html", "html": tail})
    return verified(blocks, body)

def verified(blocks, body):
    """Only keep a parse that reproduces the original exactly. Anything else
    (nested templates, Liquid control flow) is kept verbatim so nothing is lost."""
    rendered = "\n".join(x for x in (block_out(b, True) for b in blocks) if x)
    if rendered.strip() == body.strip():
        return blocks
    return [{"id": uid("b"), "type": "html", "html": body.strip()}]

def md_blocks(body):
    out = []
    for c in re.split(r"\n\s*\n", body.strip()):
        c = c.strip()
        if not c: continue
        if c.startswith(">"):
            out.append({"id": uid("b"), "type": "quote",
                        "text": " ".join(l.lstrip("> ").strip() for l in c.split("\n"))})
        elif c.startswith("### "): out.append({"id": uid("b"), "type": "heading", "level": 3, "text": c[4:]})
        elif c.startswith("## "):  out.append({"id": uid("b"), "type": "heading", "level": 2, "text": c[3:]})
        elif re.match(r"^---+$", c): out.append({"id": uid("b"), "type": "divider"})
        elif c.startswith("- "):
            out.append({"id": uid("b"), "type": "list", "ordered": False,
                        "items": [l[2:].strip() for l in c.split("\n") if l.strip().startswith("- ")]})
        elif c.startswith("<"):    out.append({"id": uid("b"), "type": "html", "html": c})
        else:                      out.append({"id": uid("b"), "type": "paragraph", "text": c})
    return out

items = []

for p in sorted(glob.glob("_posts/*")):
    fm, body = split_fm(io.open(p, encoding="utf-8").read())
    base = os.path.basename(p)
    items.append({"id": uid("post"), "kind": "post", "status": "ready", "path": p,
                  "slug": base[11:].rsplit(".", 1)[0], "title": fm_get(fm, "title"),
                  "date": base[:10], "datetime": fm_raw(fm, "date"),
                  "titleRaw": fm_raw(fm, "title"), "category": fm_get(fm, "categories"),
                  "blocks": html_blocks(body) if p.endswith(".html") else md_blocks(body)})

for p in sorted(glob.glob("*.html")):
    fm, body = split_fm(io.open(p, encoding="utf-8").read())
    items.append({"id": uid("page"), "kind": "page", "status": "ready", "path": p,
                  "title": fm_get(fm, "title"), "titleRaw": fm_raw(fm, "title"),
                  "permalink": fm_get(fm, "permalink"),
                  "heading": fm_get(fm, "heading"), "layout": fm_get(fm, "layout") or "page",
                  "blocks": html_blocks(body)})

for p in sorted(glob.glob("_galleries/*.md")):
    fm, _ = split_fm(io.open(p, encoding="utf-8").read())
    imgs, cur = [], None
    for line in fm.split("\n"):                      # line-wise: alt is an optional next line
        m = re.match(r"\s*-\s*src:\s*(\S+)\s*$", line)
        if m:
            cur = {"src": m.group(1), "alt": ""}; imgs.append(cur); continue
        a = re.match(r'\s*alt:\s*"(.*)"\s*$', line)
        if a and cur is not None:
            cur["alt"] = a.group(1)
    items.append({"id": uid("gal"), "kind": "gallery", "status": "ready", "path": p,
                  "title": fm_get(fm, "title"), "order": int(fm_get(fm, "order") or 1),
                  "cover": fm_get(fm, "cover"), "images": imgs})

cfg = io.open("_config.yml", encoding="utf-8").read()
nav = [{"title": t.strip(), "url": u.strip()} for t, u in
       re.findall(r"-\s*title:\s*(.+)\n\s*url:\s*(.+)",
                  io.open("_data/navigation.yml", encoding="utf-8").read())]
fl = re.search(r'class="footer-easter">(.*?)</p>',
               io.open("_includes/footer.html", encoding="utf-8").read(), re.S)
items.append({"id": "site001", "kind": "site", "status": "ready", "title": "Site settings",
              "siteTitle": fm_get(cfg, "title"), "tagline": fm_get(cfg, "tagline"),
              "footerLine": fl.group(1).strip() if fl else "", "nav": nav})

# Stable ids keyed by file path, so re-dumping overwrites rather than duplicates.
IDS = {
 "_posts/2026-01-02-choosing-life-when-you-want-to-die.html": "seed001",
 "_posts/2026-01-02-me-myself-and-the-weird-uk.html": "seed003",
 "_posts/2026-01-02-we-dont-want-your-yuppy-flats-we-are-happy-with-our-rats.html": "seed005",
 "_posts/2026-10-29-on-greater-good-arguments-in-ai-safety.md": "seed007",
 "about.html": "seed017", "index.html": "seed031", "photos.html": "seed033",
 "blog.html": "seed042", "404.html": "seed043",
 "_galleries/candids.md": "seed035", "_galleries/events.md": "seed036",
 "_galleries/people.md": "seed037", "_galleries/places.md": "seed038",
 "_galleries/protests.md": "seed039", "_galleries/skydiving.md": "seed040",
}
ops = []
for i in items:
    i["id"] = IDS.get(i.get("path"), "seed041" if i["kind"] == "site" else i["id"])
    ops.append({"op": "set", "path": "items/" + i["id"], "data": i, "ifVersion": 1})
print(json.dumps(ops, ensure_ascii=False))

#!/usr/bin/env python3
"""Read the site into mari.im studio documents (a JSON list on stdout).

Every parsed block is rendered again and compared with its source; whatever does
not come back identical (Liquid, nested markup) stays a verbatim raw-HTML block.
"""
import glob, html as H, io, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apply_studio import _unquote, block_out, read


def split_fm(t):
    m = re.match(r"^---\n(.*?)\n---\n?(.*)$", t, re.S)
    return (m.group(1), m.group(2)) if m else ("", t)


def fm_raw(fm, k):
    m = re.search(r"(?m)^%s:[ ]*(.*)$" % k, fm)
    return m.group(1).strip() if m else ""


def fm_get(fm, k):
    return _unquote(fm_raw(fm, k))


def md_inline(s):
    s = re.sub(r'<a href="([^"]*)">(.*?)</a>', r"[\2](\1)", s, flags=re.S)
    s = re.sub(r"</?strong>", "**", s)
    s = re.sub(r"</?em>", "*", s)
    return H.unescape(re.sub(r"<[^>]+>", "", s)).strip()


def parse_chunk(chunk):
    tag = re.match(r"<(\w+)", chunk).group(1)
    inner = re.sub(r"^<[^>]+>|</\w+>$", "", chunk)
    if tag == "hr":
        return {"type": "divider"}
    if tag == "figure":
        im = re.search(r'<img src="([^"]*)" alt="([^"]*)"', chunk)
        return {"type": "image", "src": im.group(1), "alt": H.unescape(im.group(2))} if im else None
    if tag in ("ul", "ol"):
        return {"type": "list", "ordered": tag == "ol",
                "items": [md_inline(x) for x in re.findall(r"<li>(.*?)</li>", chunk, re.S)]}
    if tag in ("h2", "h3"):
        return {"type": "heading", "level": int(tag[1]), "text": md_inline(inner)}
    if tag == "blockquote":
        return {"type": "quote", "text": md_inline(inner)}
    label = re.match(r"^<strong>([^<]*)</strong>$", inner)
    if label:
        return {"type": "label", "text": H.unescape(label.group(1))}
    return {"type": "paragraph", "text": md_inline(inner)}


def squash(t):
    """Drop blank lines and indentation, which mean nothing between HTML blocks."""
    return re.sub(r"\n\s+", "\n", t.strip())


def html_blocks(body):
    whole = [{"type": "html", "html": body.strip()}]
    if "<main" in body:                              # a page template, not prose
        return whole
    out, pos = [], 0
    for m in re.finditer(r"<(figure|p|ul|ol|h2|h3|blockquote)\b[^>]*>.*?</\1>|<hr\s*/?>", body, re.S):
        gap, pos = body[pos:m.start()].strip(), m.end()
        if gap:
            out.append({"type": "html", "html": gap})
        b = parse_chunk(m.group(0))
        out.append(b if b and block_out(b, True) == m.group(0) else {"type": "html", "html": m.group(0)})
    if body[pos:].strip():
        out.append({"type": "html", "html": body[pos:].strip()})
    return out if squash("\n".join(block_out(b, True) for b in out)) == squash(body) else whole


def md_blocks(body):
    out = []
    for c in (x.strip() for x in re.split(r"\n\s*\n", body.strip())):
        if c.startswith("> "):
            b = {"type": "quote", "text": "\n".join(l[2:] for l in c.split("\n"))}
        elif re.match(r"#{2,3} ", c):
            b = {"type": "heading", "level": len(c.split(" ")[0]), "text": c.split(" ", 1)[1]}
        elif c == "---":
            b = {"type": "divider"}
        elif c.startswith("- "):
            b = {"type": "list", "ordered": False, "items": [l[2:] for l in c.split("\n")]}
        else:
            b = {"type": "paragraph", "text": c}
        out.append(b if block_out(b, False) == c else {"type": "html", "html": c})
    return out


def dump():
    items = []

    def add(kind, path, **fields):
        fields.update(id=re.sub(r"[^A-Za-z0-9._-]", "-", path), kind=kind, path=path)
        for n, b in enumerate(fields.get("blocks", [])):
            b["id"] = "b%d" % n
        items.append(fields)

    for p in sorted(glob.glob("*.html")):
        fm, body = split_fm(read(p))
        if fm_raw(fm, "redirect_to"):                # only forwards an old address
            continue
        add("page", p, title=fm_get(fm, "title"), titleRaw=fm_raw(fm, "title"), permalink=fm_get(fm, "permalink"),
            heading=fm_get(fm, "heading"), layout=fm_get(fm, "layout"), blocks=html_blocks(body))
    for p in sorted(glob.glob("_posts/*")):
        fm, body = split_fm(read(p))
        stem = os.path.basename(p).rsplit(".", 1)[0]
        add("post", p, title=fm_get(fm, "title"), titleRaw=fm_raw(fm, "title"), date=stem[:10], slug=stem[11:],
            datetime=fm_raw(fm, "date"), category=fm_get(fm, "categories"),
            blocks=html_blocks(body) if p.endswith(".html") else md_blocks(body))
    for p in sorted(glob.glob("_galleries/*.md")):
        fm, _ = split_fm(read(p))
        add("gallery", p, title=fm_get(fm, "title"), order=int(fm_get(fm, "order")), cover=fm_get(fm, "cover"),
            images=[{"src": s, "alt": a} for s, a in
                    re.findall(r'(?m)^  - src: (\S+)$(?:\n    alt: "(.*)"$)?', fm)])
    cfg = read("_config.yml")
    add("site", "site-settings", title="Site settings", siteTitle=fm_get(cfg, "title"), tagline=fm_get(cfg, "tagline"),
        footerLine=H.unescape(re.search(r'(?s)class="footer-easter">(.*?)</p>', read("_includes/footer.html")).group(1)),
        nav=[{"title": _unquote(t), "url": u} for t, u in
             re.findall(r"- title: (.+)\n  url: (.+)", read("_data/navigation.yml"))])
    return items


if __name__ == "__main__":
    print(json.dumps(dump(), ensure_ascii=False))

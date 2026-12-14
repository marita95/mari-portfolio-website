#!/usr/bin/env python3
"""Build the mari.im studio page with the site's current content inside it.

Usage: python3 tools/build_studio.py out.html     (then publish it to the artifact)
"""
import io, json, os, sys
here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, here)
from dump_studio import dump

part = lambda n: io.open(os.path.join(here, "studio", n), encoding="utf-8").read()
data = json.dumps(dump(), ensure_ascii=False).replace("<", "\\u003c")
page = part("template.html").replace("/*SITE*/", data).replace("/*EDITOR*/", part("editor.js"))
io.open(sys.argv[1], "w", encoding="utf-8").write(page)

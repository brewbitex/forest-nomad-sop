#!/usr/bin/env python3
"""Stamp the stylesheet and script links with a version.

GitHub Pages serves assets with a cache lifetime, so without this a returning
phone can run new HTML against an old filters.js. Stamping the links means a
publish always takes effect at once.
"""
import os, re, subprocess, sys

R = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
ASSETS = ("responsive.css", "filters.css", "dishes.css", "filters.js", "favicon.svg")

ver = sys.argv[1] if len(sys.argv) > 1 else subprocess.run(
    ["git", "rev-parse", "--short", "HEAD"], cwd=R,
    capture_output=True, text=True).stdout.strip() or "dev"

n = 0
for f in sorted(os.listdir(R)):
    if not f.endswith(".html"): continue
    p = os.path.join(R, f)
    s = open(p).read()
    before = s
    for a in ASSETS:
        s = re.sub(r'(href|src)="%s(\?v=[^"]*)?"' % re.escape(a),
                   lambda m, a=a: '%s="%s?v=%s"' % (m.group(1), a, ver), s)
    if s != before:
        open(p, "w").write(s); n += 1
print(f"stamped {n} page(s) with v={ver}")

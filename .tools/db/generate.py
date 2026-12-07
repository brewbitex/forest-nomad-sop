#!/usr/bin/env python3
"""Regenerate the site's dish content from forest_nomad.

Rewrites only the parts the database owns — each SOP page's steps and title,
and each kitchen page's groups, buttons and group names. Everything else in
the pages (styling, the filter bar, the runtime) is left alone.

    python3 generate.py            # write the pages
    python3 generate.py --check    # report what would change, write nothing
"""
import json, os, re, subprocess, sys, html as H

SITE   = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DOCKER = "/Applications/Docker.app/Contents/Resources/bin/docker"
PALETTE = {
    "blue":   "--deep:#1F4FA6; --edge:#143869; --on:#ffffff; --ink:#1F4FA6",
    "red":    "--deep:#C01B2E; --edge:#85121F; --on:#ffffff; --ink:#C01B2E",
    "green":  "--deep:#137A3C; --edge:#0C5227; --on:#ffffff; --ink:#137A3C",
    "yellow": "--deep:#E8B007; --edge:#A37B00; --on:#1c1917; --ink:#7A5C00",
}
HEAD_H, ITEM_H = 22, 40

QUERY = """
SELECT json_agg(k ORDER BY k.position) FROM (
  SELECT kk.slug, kk.page, kk.position, kk.columns, kk.name_en, kk.name_hi,
         (SELECT json_agg(g ORDER BY g.position) FROM (
            SELECT gg.position, gg.name_en, gg.name_hi, gg.colour, gg.icon,
                   (SELECT json_agg(d ORDER BY d.position) FROM (
                      SELECT dd.position, dd.slug, dd.label_en, dd.title_en,
                             s.steps_en, s.steps_hi, s.version
                      FROM dish dd
                      JOIN sop s ON s.dish_id = dd.id AND s.is_current
                      WHERE dd.group_id = gg.id) d) AS items
            FROM dish_group gg WHERE gg.kitchen_id = kk.id) g) AS groups
  FROM kitchen kk) k;
"""


def fetch():
    out = subprocess.run(
        [DOCKER, "exec", "n8n-postgres", "psql", "-U", "n8n", "-d", "forest_nomad",
         "-At", "-c", QUERY],
        capture_output=True, text=True, check=True).stdout.strip()
    return json.loads(out)


def pack(groups, ncols):
    """Ordered partition: the smallest achievable tallest column."""
    hs = [HEAD_H + ITEM_H * len(g["items"]) for g in groups]

    def fits(limit):
        cols, run = 1, 0
        for h in hs:
            if h > limit: return False
            if run + h > limit: cols, run = cols + 1, 0
            run += h
        return cols <= ncols

    lo, hi = max(hs), sum(hs)
    while lo < hi:
        mid = (lo + hi) // 2
        if fits(mid): hi = mid
        else: lo = mid + 1
    cols, cur, run = [], [], 0
    for g, h in zip(groups, hs):
        if cur and run + h > lo: cols.append(cur); cur, run = [], 0
        cur.append(g); run += h
    if cur: cols.append(cur)
    while len(cols) < ncols: cols.append([])
    return cols


def js(s):
    return "'" + s.replace("\\", "\\\\").replace("'", "\\'") + "'"


def kitchen_page(k, src):
    cols = pack(k["groups"], k["columns"])
    out, n = ['<div class="cols">\n'], 0
    for col in cols:
        out.append('\n    <div class="col">\n')
        for g in col:
            n += 1
            out.append('      <div style="%s" data-icon="%s">\n' % (PALETTE[g["colour"]], g["icon"]))
            out.append('        <h2 class="grp">{{ g%d }}</h2>\n' % n)
            for it in g["items"]:
                out.append('        <a class="item" href="%s.html">%s</a>\n'
                           % (it["slug"], H.escape(it["label_en"], quote=False)))
            out.append('      </div>\n')
        out.append('    </div>\n')
    out.append('\n  </div>')

    m = re.search(r'<div class="cols">.*?\n  </div>', src, re.S)
    src = src[:m.start()] + "".join(out) + src[m.end():]

    ordered = [g for col in cols for g in col]
    arrays = re.findall(r"g:\s*\[.*?\]", src, re.S)
    src = src.replace(arrays[0], "g: [%s]" % ", ".join(js(g["name_en"]) for g in ordered), 1)
    src = src.replace(arrays[1], "g: [%s]" % ", ".join(js(g["name_hi"]) for g in ordered), 1)

    ni = sum(len(g["items"]) for g in k["groups"]); ng = len(k["groups"])
    src = re.sub(r"count: '\d+ SOPs · \d+ groups'", "count: '%d SOPs · %d groups'" % (ni, ng), src, count=1)
    src = re.sub(r"count: '\d+ SOP · \d+ ग्रुप'", "count: '%d SOP · %d ग्रुप'" % (ni, ng), src, count=1)
    return src


def sop_page(it, src):
    src = re.sub(r"<h1>.*?</h1>", "<h1>%s</h1>" % H.escape(it["title_en"], quote=False), src, count=1, flags=re.S)

    # the markup must carry one hole per step, or extra steps are silently
    # dropped and removed ones leave empty cards
    n = len(it["steps_en"])
    steps = "\n".join(
        '    <div class="step"><span class="n">%d</span><p class="t">{{ s%d }}</p></div>' % (i, i)
        for i in range(1, n + 1))
    src = re.sub(r'  <div class="steps">\n.*?\n  </div>',
                 '  <div class="steps">\n%s\n  </div>' % steps, src, count=1, flags=re.S)
    for name, steps in (("EN", it["steps_en"]), ("HI", it["steps_hi"])):
        body = ",\n".join("      " + js(s) for s in steps)
        src = re.sub(r"const %s = \[[\s\S]*?\n    \];" % name,
                     "const %s = [\n%s\n    ];" % (name, body), src, count=1)
    return src


def main():
    check = "--check" in sys.argv
    data = fetch()
    changed = []
    for k in data:
        p = os.path.join(SITE, k["page"])
        src = open(p).read()
        new = kitchen_page(k, src)
        if new != src:
            changed.append(k["page"])
            if not check: open(p, "w").write(new)
        for g in k["groups"]:
            for it in g["items"]:
                sp = os.path.join(SITE, it["slug"] + ".html")
                s2 = open(sp).read()
                n2 = sop_page(it, s2)
                if n2 != s2:
                    changed.append(it["slug"] + ".html")
                    if not check: open(sp, "w").write(n2)
    nd = sum(len(g["items"]) for k in data for g in k["groups"])
    print(f"database: {len(data)} kitchens, "
          f"{sum(len(k['groups']) for k in data)} groups, {nd} dishes")
    if changed:
        print(("would change " if check else "rewrote ") + f"{len(changed)} page(s):")
        for c in changed[:20]: print("   ", c)
        if len(changed) > 20: print(f"    ... and {len(changed)-20} more")
    else:
        print("site already matches the database - nothing to write")
    return 0


if __name__ == "__main__":
    sys.exit(main())

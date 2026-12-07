"""Rebuild a kitchen page's group structure from a declarative spec.

Reuses the existing item links, so no dish can be lost or invented: the
script asserts that the spec covers exactly the items already on the page.
"""
import re, os, sys, json

R = os.path.expanduser("~/Desktop/forest-nomad-sop-site")
PALETTE = {
    "blue":   "--deep:#1F4FA6; --edge:#143869; --on:#ffffff; --ink:#1F4FA6",
    "red":    "--deep:#C01B2E; --edge:#85121F; --on:#ffffff; --ink:#C01B2E",
    "green":  "--deep:#137A3C; --edge:#0C5227; --on:#ffffff; --ink:#137A3C",
    "yellow": "--deep:#E8B007; --edge:#A37B00; --on:#1c1917; --ink:#7A5C00",
}
HEAD_H, ITEM_H = 22, 40


def load_items(page):
    s = open(os.path.join(R, page)).read()
    pairs = re.findall(r'<a class="item" href="([^"]+)">(.*?)</a>', s)
    return s, [(h, l) for h, l in pairs]


def build(page, spec, ncols):
    s, pairs = load_items(page)
    # keyed by href: labels like "Classic" repeat across groups, hrefs do not
    label_of = dict(pairs)
    assert len(label_of) == len(pairs), f"{page}: duplicate href on the page"

    spec_hrefs = [h for g in spec for h in g["items"]]
    assert len(spec_hrefs) == len(set(spec_hrefs)), f"{page}: spec repeats an href"
    missing = [h for h in spec_hrefs if h not in label_of]
    assert not missing, f"{page}: not on the page: {missing}"
    omitted = [h for h in label_of if h not in set(spec_hrefs)]
    assert not omitted, f"{page}: spec omits {omitted}"

    # balance the groups across the columns, keeping reading order.
    # binary search the smallest achievable tallest-column height, then pack
    # to it: this is the classic ordered partition, so no column is starved
    # and none is left carrying the remainder.
    heights = [HEAD_H + ITEM_H * len(g["items"]) for g in spec]

    def packs_within(limit):
        used_cols, run = 1, 0
        for h in heights:
            if h > limit: return None
            if run + h > limit:
                used_cols += 1; run = 0
            run += h
        return used_cols <= ncols

    lo, hi = max(heights), sum(heights)
    while lo < hi:
        mid = (lo + hi) // 2
        if packs_within(mid): hi = mid
        else: lo = mid + 1
    limit = lo

    cols, cur, run = [], [], 0
    for g, h in zip(spec, heights):
        if cur and run + h > limit:
            cols.append(cur); cur, run = [], 0
        cur.append(g); run += h
    if cur: cols.append(cur)
    while len(cols) < ncols: cols.append([])
    assert len(cols) == ncols, f"{page}: packed into {len(cols)} columns, wanted {ncols}"

    used = {}
    out = ['<div class="cols">\n']
    n = 0
    for col in cols:
        out.append('\n    <div class="col">\n')
        for g in col:
            n += 1
            out.append('      <div style="%s" data-icon="%s">\n' % (PALETTE[g["colour"]], g["icon"]))
            out.append('        <h2 class="grp">{{ g%d }}</h2>\n' % n)
            for href in g["items"]:
                out.append('        <a class="item" href="%s">%s</a>\n' % (href, label_of[href]))
            out.append('      </div>\n')
        out.append('    </div>\n')
    out.append('\n  </div>')
    cols_html = "".join(out)

    # swap the columns block
    m = re.search(r'<div class="cols">.*?\n  </div>', s, re.S)
    assert m, f"{page}: no cols block"
    s = s[:m.start()] + cols_html + s[m.end():]

    # swap the group-name arrays and the counts
    en = ", ".join("'%s'" % g["en"].replace("'", "\\'") for g in spec)
    hi = ", ".join("'%s'" % g["hi"].replace("'", "\\'") for g in spec)
    arrays = re.findall(r"g:\s*\[.*?\]", s, re.S)
    assert len(arrays) == 2, f"{page}: found {len(arrays)} g arrays"
    s = s.replace(arrays[0], "g: [%s]" % en, 1)
    s = s.replace(arrays[1], "g: [%s]" % hi, 1)
    ni = len(pairs); ng = len(spec)
    s = re.sub(r"count: '\d+ SOPs · \d+ groups'", "count: '%d SOPs · %d groups'" % (ni, ng), s, count=1)
    s = re.sub(r"count: '\d+ SOP · \d+ ग्रुप'", "count: '%d SOP · %d ग्रुप'" % (ni, ng), s, count=1)

    open(os.path.join(R, page), "w").write(s)
    tallest = max(sum(HEAD_H + ITEM_H * len(g["items"]) for g in c) for c in cols)
    print(f"{page}: {ng} groups, {ni} items, {ncols} columns, tallest column {tallest}px")
    for i, c in enumerate(cols, 1):
        print("   col%-2d %s" % (i, " / ".join(g["en"] for g in c)))


if __name__ == "__main__":
    cfg = json.load(open(sys.argv[1]))
    build(cfg["page"], cfg["groups"], cfg["ncols"])

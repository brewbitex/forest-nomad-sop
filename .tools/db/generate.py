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
                             s.steps_en, s.steps_hi, s.version, s.layout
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



PALETTE_VARS = {
    "blue":   "--tint:#E4EDF9;--edge:#A9C4EA;--deep:#1F4FA6;--on:#ffffff;--ink:#1F4FA6",
    "red":    "--tint:#FBE5E8;--edge:#EDA6AF;--deep:#C01B2E;--on:#ffffff;--ink:#C01B2E",
    "green":  "--tint:#E1F3E7;--edge:#9CD5B0;--deep:#137A3C;--on:#ffffff;--ink:#137A3C",
    "yellow": "--tint:#FDF4D8;--edge:#F0D78A;--deep:#E8B007;--on:#1c1917;--ink:#7A5C00",
}

RICH_PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow">
<meta name="theme-color" content="#2F3C2C">
<meta name="description" content="Forest Nomad kitchen SOP - {title}">
<title>SOP &middot; {title}</title>
<link rel="icon" href="favicon.svg" type="image/svg+xml">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@500;600;700;800&amp;family=Noto+Sans+Devanagari:wght@500;600;700;800&amp;display=swap" rel="stylesheet">
<link rel="stylesheet" href="sop-rich.css">
</head>
<body style="{vars}">
<div class="wrap" id="app"></div>
<div class="sheet" id="sheet" hidden></div>
<script>
var DATA = {data};
var BACK = "{back}";
var TITLE = "{title_js}";
var QTY = {{}};
(DATA.qty || []).forEach(function (q) {{ QTY[q.id] = q; }});
var PORTIONS = 1;

function lang() {{
  try {{ return localStorage.getItem('fn_sop_lang') === 'hi' ? 'hi' : 'en'; }} catch (e) {{ return 'en'; }}
}}
function el(tag, cls, text) {{
  var n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = text;
  return n;
}}

/* 100 -> "100", 1.5 -> "1 1/2", 0.3333 -> "1/3" */
function num(n) {{
  var r = Math.round(n * 100) / 100;
  if (Math.abs(r - Math.round(r)) < 0.01) return String(Math.round(r));
  var whole = Math.floor(r), frac = r - whole;
  var map = [[0.125, '1/8'], [0.25, '1/4'], [1 / 3, '1/3'], [0.5, '1/2'], [2 / 3, '2/3'], [0.75, '3/4']];
  for (var i = 0; i < map.length; i++) {{
    if (Math.abs(frac - map[i][0]) < 0.04) return (whole ? whole + ' ' : '') + map[i][1];
  }}
  return String(r);
}}
function amount(m) {{
  if (!m) return '\u2014';
  var n = (m.n || 0) * PORTIONS;
  if (!n) return m.u || '';
  var unit = (n > 1 && m.uN) ? m.uN : (m.u || '');
  return (num(n) + ' ' + unit).trim();
}}
function resolve(text) {{
  return text.replace(/\\{{(\\w+)\\}}/g, function (_, id) {{
    var q = QTY[id];
    if (!q) return '?';
    var out = amount(q.short || q.w);
    // a weight alone means nothing at a station: give the piece count too
    if (q.count) out += ' (' + amount(q.count) + ')';
    return out;
  }});
}}

function renderSheet(d) {{
  var sheet = document.getElementById('sheet');
  sheet.innerHTML = '';
  var card = el('div', 'card');
  card.appendChild(el('h2', null, d.miseTitle));
  card.appendChild(el('p', 'note', d.miseNote));
  // not amount(): that would multiply the portion count by itself
  card.appendChild(el('p', 'forwhat',
    PORTIONS + ' ' + (PORTIONS > 1 ? d.portionWordN : d.portionWord)));

  var t = el('table', 'mise-t');
  var thead = el('thead'), hr = el('tr');
  d.cols.forEach(function (c) {{ hr.appendChild(el('th', null, c)); }});
  thead.appendChild(hr); t.appendChild(thead);
  var tb = el('tbody');
  (DATA.qty || []).forEach(function (q) {{
    var tr = el('tr');
    tr.appendChild(el('td', null, d.names[q.id] || q.id));
    tr.appendChild(el('td', 'num', amount(q.w)));
    tr.appendChild(el('td', 'alt', amount(q.s)));
    tr.appendChild(el('td', 'eye', amount(q.e)));
    tb.appendChild(tr);
  }});
  t.appendChild(tb);
  card.appendChild(t);

  var kit = el('div', 'kit');
  kit.appendChild(el('b', null, d.equipTitle));
  d.equipment.forEach(function (k) {{ kit.appendChild(el('span', null, k)); }});
  card.appendChild(kit);

  var close = el('button', 'close', d.close);
  close.type = 'button';
  close.addEventListener('click', hideSheet);
  card.appendChild(close);
  card.addEventListener('click', function (e) {{ e.stopPropagation(); }});
  sheet.appendChild(card);
  sheet.addEventListener('click', hideSheet);
}}
function showSheet() {{ document.getElementById('sheet').hidden = false; }}
function hideSheet() {{ document.getElementById('sheet').hidden = true; }}
document.addEventListener('keydown', function (e) {{ if (e.key === 'Escape') hideSheet(); }});

function render() {{
  var L = lang(), d = DATA[L] || DATA.en;
  var app = document.getElementById('app');
  var wasOpen = !document.getElementById('sheet').hidden;
  app.innerHTML = '';

  var top = el('div', 'topline');
  var back = el('a', 'back'); back.href = BACK;
  back.innerHTML = '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" aria-hidden="true">' +
    '<path d="M20 12H4m0 0 6-6m-6 6 6 6" stroke="currentColor" stroke-width="2.5" ' +
    'stroke-linecap="round" stroke-linejoin="round"/></svg>BACK';
  top.appendChild(back);
  top.appendChild(el('h1', null, TITLE));

  var pw = el('div', 'portions');
  (DATA.portions || [1]).forEach(function (p) {{
    var b = el('button', 'pbtn' + (p === PORTIONS ? ' on' : ''), String(p));
    b.type = 'button';
    b.setAttribute('aria-pressed', p === PORTIONS ? 'true' : 'false');
    b.addEventListener('click', function () {{ PORTIONS = p; render(); }});
    pw.appendChild(b);
  }});
  pw.appendChild(el('span', 'plabel', PORTIONS > 1 ? d.portionWordN : d.portionWord));
  top.appendChild(pw);
  top.appendChild(el('span', 'badge ghost', d.time));

  var mb = el('button', 'measure', d.measureLabel);
  mb.type = 'button';
  mb.addEventListener('click', showSheet);
  top.appendChild(mb);

  var lb = el('button', 'lang', L === 'hi' ? 'ENGLISH' : '\u0939\u093f\u0902\u0926\u0940');
  lb.type = 'button';
  lb.addEventListener('click', function () {{
    try {{ localStorage.setItem('fn_sop_lang', L === 'hi' ? 'en' : 'hi'); }} catch (e) {{}}
    render();
  }});
  top.appendChild(lb);
  app.appendChild(top);

  var bar = el('div', 'flagbar');
  ['#1F4FA6', '#ffffff', '#C01B2E', '#137A3C', '#E8B007'].forEach(function (c) {{
    var sp = el('span');
    sp.style.background = c;
    if (c === '#ffffff') sp.style.boxShadow = 'inset 0 0 0 1px #e7e5e4';
    bar.appendChild(sp);
  }});
  app.appendChild(bar);

  if (PORTIONS > 1 && d.scaleNote) app.appendChild(el('div', 'scalenote', d.scaleNote));

  var m = el('div', 'method');
  d.method.forEach(function (s, i) {{
    var row = el('div', 'mstep');
    row.appendChild(el('span', 'n', String(i + 1)));
    var body = el('div');
    body.appendChild(el('p', null, resolve(s.d)));
    if (s.crit) body.appendChild(el('span', 'crit', s.crit));
    row.appendChild(body);
    m.appendChild(row);
  }});
  app.appendChild(m);

  var foot = el('div', 'footrow');
  var w = el('div', 'watch');
  w.appendChild(el('b', null, d.watchTitle));
  d.watch.forEach(function (x) {{ w.appendChild(el('span', null, x)); }});
  foot.appendChild(w);
  foot.appendChild(el('div', 'pass', d.pass));
  app.appendChild(foot);

  renderSheet(d);
  document.getElementById('sheet').hidden = !wasOpen;
  document.documentElement.lang = L;
}}
render();
</script>
</body>
</html>
"""


def rich_page(it, colour, back, title):
    import json as _json
    return RICH_PAGE.format(
        title=H.escape(title, quote=False),
        title_js=title.replace("\\", "\\\\").replace('"', '\\"'),
        vars=PALETTE_VARS[colour],
        back=back,
        data=_json.dumps(it["layout"], ensure_ascii=False),
    )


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
                s2 = open(sp).read() if os.path.exists(sp) else ""
                if it.get("layout"):
                    n2 = rich_page(it, g["colour"], k["page"], it["title_en"])
                else:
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

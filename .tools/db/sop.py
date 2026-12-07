#!/usr/bin/env python3
"""Read and change Forest Nomad SOPs in the forest_nomad database.

  sop.py list [kitchen]            every dish, with its current version
  sop.py show   <slug>             the current SOP
  sop.py history <slug>            every version, newest first
  sop.py set <slug> --en FILE [--hi FILE] [--note "why"]
  sop.py revert <slug> <version>   bring an old version back as a new one

Changing an SOP always goes through set_sop(), which retires the current
version and inserts the next one, so nothing is overwritten and the history
is complete. Afterwards run generate.py to rebuild the pages.
"""
import argparse, json, subprocess, sys, os

DOCKER = "/Applications/Docker.app/Contents/Resources/bin/docker"
DB = ["exec", "n8n-postgres", "psql", "-U", "n8n", "-d", "forest_nomad", "-v", "ON_ERROR_STOP=1"]


def q(sql, json_mode=True):
    r = subprocess.run([DOCKER] + DB + (["-At"] if json_mode else []) + ["-c", sql],
                       capture_output=True, text=True)
    if r.returncode:
        sys.exit("database error:\n" + (r.stderr.strip() or r.stdout.strip()))
    return r.stdout.strip()


def lit(s):
    return "'" + str(s).replace("'", "''") + "'"


def arr(xs):
    return "ARRAY[" + ",".join(lit(x) for x in xs) + "]::text[]"


def steps_from(path):
    lines = [l.rstrip() for l in open(path, encoding="utf-8").read().splitlines()]
    steps = [l.strip() for l in lines if l.strip()]
    if not steps:
        sys.exit(f"{path}: no steps found (one step per line, blank lines ignored)")
    return steps


def cmd_list(a):
    where = f"WHERE k.slug = {lit(a.kitchen)}" if a.kitchen else ""
    rows = q(f"""SELECT json_agg(x) FROM (
        SELECT k.slug AS kitchen, g.name_en AS grp, d.slug, d.title_en, s.version
        FROM kitchen k JOIN dish_group g ON g.kitchen_id=k.id
        JOIN dish d ON d.group_id=g.id JOIN sop s ON s.dish_id=d.id AND s.is_current
        {where} ORDER BY k.position, g.position, d.position) x""")
    for r in json.loads(rows or "[]"):
        print(f"  v{r['version']:<3} {r['slug']:<34} {r['kitchen']:<15} {r['grp']:<22} {r['title_en']}")


def cmd_show(a):
    row = q(f"""SELECT json_agg(x) FROM (
        SELECT d.title_en, s.version, s.steps_en, s.steps_hi, s.created_at, s.note, s.changed_by
        FROM dish d JOIN sop s ON s.dish_id=d.id AND s.is_current
        WHERE d.slug = {lit(a.slug)}) x""")
    data = json.loads(row or "[]")
    if not data: sys.exit(f"no dish with slug {a.slug}")
    r = data[0]
    print(f"{r['title_en']}   (v{r['version']}, {r['created_at'][:19]}, by {r['changed_by']})")
    if r["note"]: print(f"note: {r['note']}")
    print("\nEnglish:")
    for i, s in enumerate(r["steps_en"], 1): print(f"  {i}. {s}")
    if r["steps_hi"]:
        print("\nHindi:")
        for i, s in enumerate(r["steps_hi"], 1): print(f"  {i}. {s}")


def cmd_history(a):
    rows = q(f"""SELECT json_agg(x) FROM (
        SELECT s.version, s.is_current, s.created_at, s.retired_at, s.note, s.changed_by,
               cardinality(s.steps_en) AS steps
        FROM dish d JOIN sop s ON s.dish_id=d.id
        WHERE d.slug={lit(a.slug)} ORDER BY s.version DESC) x""")
    data = json.loads(rows or "[]")
    if not data: sys.exit(f"no dish with slug {a.slug}")
    for r in data:
        mark = "current" if r["is_current"] else f"retired {r['retired_at'][:19]}"
        print(f"  v{r['version']:<3} {r['steps']} steps  {r['created_at'][:19]}  {mark:<28} {r['note'] or ''}")


def cmd_set(a):
    en = steps_from(a.en)
    if a.hi:
        hi = steps_from(a.hi)
    elif a.drop_hi:
        hi = []
    else:
        # keep the Hindi already on record rather than silently wiping it
        cur = json.loads(q(f"""SELECT json_agg(x) FROM (
            SELECT s.steps_hi FROM dish d JOIN sop s ON s.dish_id=d.id AND s.is_current
            WHERE d.slug={lit(a.slug)}) x""") or "[]")
        hi = (cur[0]["steps_hi"] if cur else []) or []
        if hi and len(hi) != len(en):
            sys.exit(f"the English now has {len(en)} steps but the Hindi on record has "
                     f"{len(hi)}.\nPass --hi FILE with matching Hindi, or --drop-hi to "
                     f"publish English only.")
        if hi:
            print(f"keeping the {len(hi)} Hindi steps already on record")
    if hi and len(hi) != len(en):
        sys.exit(f"Hindi has {len(hi)} steps but English has {len(en)} - they must match")
    v = q(f"SELECT set_sop({lit(a.slug)}, {arr(en)}, {arr(hi)}, "
          f"{lit(a.note) if a.note else 'NULL'})")
    print(f"{a.slug}: now version {v} ({len(en)} steps"
          + (f", {len(hi)} Hindi" if hi else ", no Hindi") + ")")
    print("run generate.py to rebuild the pages")


def cmd_revert(a):
    rows = q(f"""SELECT json_agg(x) FROM (
        SELECT s.steps_en, s.steps_hi FROM dish d JOIN sop s ON s.dish_id=d.id
        WHERE d.slug={lit(a.slug)} AND s.version={int(a.version)}) x""")
    data = json.loads(rows or "[]")
    if not data: sys.exit(f"{a.slug} has no version {a.version}")
    r = data[0]
    v = q(f"SELECT set_sop({lit(a.slug)}, {arr(r['steps_en'])}, {arr(r['steps_hi'])}, "
          f"{lit('reverted to v' + str(a.version))})")
    print(f"{a.slug}: v{a.version} brought back as version {v}")
    print("run generate.py to rebuild the pages")


p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
sub = p.add_subparsers(dest="cmd", required=True)
s = sub.add_parser("list");    s.add_argument("kitchen", nargs="?"); s.set_defaults(fn=cmd_list)
s = sub.add_parser("show");    s.add_argument("slug");               s.set_defaults(fn=cmd_show)
s = sub.add_parser("history"); s.add_argument("slug");               s.set_defaults(fn=cmd_history)
s = sub.add_parser("set");     s.add_argument("slug"); s.add_argument("--en", required=True)
s.add_argument("--hi"); s.add_argument("--note")
s.add_argument("--drop-hi", action="store_true", help="publish English only")
s.set_defaults(fn=cmd_set)
s = sub.add_parser("revert");  s.add_argument("slug"); s.add_argument("version")
s.set_defaults(fn=cmd_revert)
a = p.parse_args(); a.fn(a)

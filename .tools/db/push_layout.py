#!/usr/bin/env python3
"""Load a quantity-token layout into forest_nomad.

The method steps carry {tokens} that scale with the portion count, so the
flat steps_en / steps_hi are resolved here at one portion before loading -
nobody reading the plain columns should ever see a raw {token}.
"""
import json, re, subprocess, sys

DOCKER = "/Applications/Docker.app/Contents/Resources/bin/docker"


def num(n):
    """100 -> '100', 1.5 -> '1 1/2', 0.3333 -> '1/3'."""
    r = round(n, 2)
    if abs(r - round(r)) < 0.01:
        return str(int(round(r)))
    whole, frac = int(r // 1), r - int(r // 1)
    for v, t in ((1/8, "1/8"), (1/4, "1/4"), (1/3, "1/3"), (1/2, "1/2"),
                 (2/3, "2/3"), (3/4, "3/4")):
        if abs(frac - v) < 0.04:
            return (f"{whole} " if whole else "") + t
    return f"{r:g}"


def amount(m, portions):
    if not m:
        return "—"
    n = m.get("n", 0) * portions
    if not n:
        return m.get("u", "")
    unit = m.get("uN") if (n > 1 and m.get("uN")) else m.get("u", "")
    return f"{num(n)} {unit}".strip()


def resolve(text, qty, portions):
    def one(mo):
        q = qty[mo.group(1)]
        out = amount(q.get("short") or q["w"], portions)
        if q.get("count"):
            out += f" ({amount(q['count'], portions)})"
        return out
    return re.sub(r"\{(\w+)\}", one, text)


def lit(s):
    return "'" + str(s).replace("'", "''") + "'"


def arr(xs):
    return "ARRAY[" + ",".join(lit(x) for x in xs) + "]::text[]"


def main(path, note):
    d = json.load(open(path))
    qty = {q["id"]: q for q in d["qty"]}
    flat = {}
    for L in ("en", "hi"):
        steps = []
        for s in d[L]["method"]:
            line = resolve(s["d"], qty, 1)
            if s.get("crit"):
                line += f" ({s['crit']})"
            steps.append(line)
        flat[L] = steps
        assert "{" not in "".join(steps), f"{L}: unresolved token"

    sql = (f"SELECT set_sop_full({lit(d['slug'])}, {arr(flat['en'])}, {arr(flat['hi'])}, "
           f"{lit(json.dumps(d, ensure_ascii=False))}::jsonb, {lit(note)})")
    r = subprocess.run([DOCKER, "exec", "n8n-postgres", "psql", "-U", "n8n",
                        "-d", "forest_nomad", "-At", "-v", "ON_ERROR_STOP=1", "-c", sql],
                       capture_output=True, text=True)
    if r.returncode:
        sys.exit("database error:\n" + (r.stderr.strip() or r.stdout.strip()))
    print(f"{d['slug']}: now version {r.stdout.strip()}")
    print("  flat EN[0]:", flat["en"][0])
    print("  flat HI[0]:", flat["hi"][0])


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])

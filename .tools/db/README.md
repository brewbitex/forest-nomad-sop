# The menu lives in Postgres

`forest_nomad` (its own database in the `n8n-postgres` container) is the
source of truth for every kitchen, group, dish and SOP. The `n8n` database,
the `adsmgr` schema and the `mtmads` schema are not touched by anything here.

The published site is static — GitHub Pages cannot reach a database, and
putting this Postgres on the internet would be a bad idea — so the pages are
**generated from** the database rather than querying it. Every SOP on the
site comes out of `forest_nomad`.

## Changing an SOP

```
python3 .tools/db/sop.py show    SOP_CF_Americano      # what is live now
python3 .tools/db/sop.py history SOP_CF_Americano      # every version
python3 .tools/db/sop.py set     SOP_CF_Americano --en steps.txt --note "new grind"
.tools/db/publish.sh "Americano: new grind"            # rebuild + push
```

`steps.txt` is one step per line, blank lines ignored. `--hi FILE` sets the
Hindi; leave it out and the Hindi already on record is kept (the command
stops if the step counts no longer match, rather than publishing a half
translated page). `--drop-hi` publishes English only.

`set` never overwrites. It retires the current version and inserts the next
one, so the old text stays queryable for ever:

```
python3 .tools/db/sop.py revert SOP_CF_Americano 2     # bring v2 back as a new version
```

A partial unique index (`sop_one_current_per_dish`) makes "exactly one live
version per dish" a guarantee of the database, not a convention.

## A richer SOP for one dish

A dish can carry a `layout` (jsonb on `sop`) and `generate.py` renders it as
a line-cook card instead of a plain step list: the method in short imperative
lines on one screen, the few things that ruin the dish called out in red, a
non-negotiable strip and the ticket time. The measurements — each ingredient
weighed, by spoon and by eye — sit behind the Measurements pill, because
nobody weighs anything while the pan is hot. Arrabbiata Basil Pasta is the
first; styling is in `sop-rich.css`.

```
python3 -c "import json;print(open('.tools/db/arrabbiata.json').read())"   # the shape
```

A layout can scale. Quantities live in a `qty` list as numbers and units,
not as text, and the method steps refer to them by `{token}`. The card then
renders at 1, 2 or 3 portions from the same data, and the Measurements sheet
follows the selection. Load one with:

```
python3 .tools/db/push_layout.py .tools/db/arrabbiata.json "why it changed"
```

That resolves the tokens at one portion and stores the result in the flat
`steps_en` / `steps_hi` as well, so nobody reading the plain columns ever
sees a raw `{token}`. `set_sop_layout(slug, layout, note)` is still there for
a layout whose steps carry no tokens.

## Files

| file | what it does |
|---|---|
| `schema.sql` | tables, the `current_sop` view and the `set_sop()` function |
| `extract.js` | one-off: read the built pages into `menu.json` |
| `gen_load_sql.py` | one-off: turn `menu.json` into `load.sql` |
| `generate.py` | database → pages. `--check` reports without writing |
| `sop.py` | read and change SOPs |
| `publish.sh` | generate, check, commit, push |

`generate.py` is idempotent and rewrites only what the database owns: each
SOP page's title and steps, and each kitchen page's groups, buttons and
group names. Styling, the filter bar and the page runtime are left alone.
It also rebuilds the step markup to match the step count, so adding or
removing a step changes the page rather than being silently dropped.

## Connecting by hand

```
/Applications/Docker.app/Contents/Resources/bin/docker exec -it n8n-postgres \
  psql -U n8n -d forest_nomad
```

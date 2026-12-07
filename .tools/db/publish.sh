#!/bin/bash
# Rebuild the pages from forest_nomad and publish them.
#   .tools/db/publish.sh "what changed"
set -euo pipefail
cd "$(dirname "$0")/../.."
MSG="${1:-Update SOPs from the database}"

echo "== regenerating from the database =="
python3 .tools/db/generate.py

# any change counts, not just the pages: a stylesheet or script edit is a
# publish too, and the HTML-only check used to swallow those silently
if [ -z "$(git status --porcelain)" ]; then
  echo "nothing to publish - no changes in the working tree"
  exit 0
fi

echo
echo "== stamping the asset links so the update takes effect at once =="
python3 .tools/stamp_assets.py "$(date +%Y%m%d%H%M)"

echo
echo "== checking the pages still work =="
node -e '
const fs=require("fs"),vm=require("vm");let bad=0;
const fl=fs.readdirSync(".").filter(f=>f.endsWith(".html"));
for(const f of fl){const m=fs.readFileSync(f,"utf8").match(/<script>\n([\s\S]*?)<\/script>/);
 try{new vm.Script(m[1],{filename:f})}catch(e){console.log(" FAIL",f,e.message);bad++}}
console.log("  "+fl.length+" page scripts parsed, "+bad+" failing");
if(bad)process.exit(1);'
for f in *.html; do
  for h in $(grep -o 'href="[A-Za-z0-9_]*\.html"' "$f" | sed 's/href="//;s/"//' | sort -u); do
    [ -f "$h" ] || { echo "  BROKEN LINK $f -> $h"; exit 1; }
  done
done
echo "  all internal links resolve"

echo
echo "== publishing =="
git add -A
git -c user.name=brewbitex -c user.email=brewbitex@gmail.com commit -q -m "$MSG"
git push -q origin site
echo "pushed: $(git log --oneline -1)"
echo "GitHub Pages rebuilds in about half a minute."

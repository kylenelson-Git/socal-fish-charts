#!/usr/bin/env bash
# Smaller code for phones (v0.10.0): comments and spaces out, nothing renamed, and every file checked before it replaces
# the original. Any problem: the code goes out as written.   bash tools/minify_web.sh <web dir>
# Used by the local gate (python3 tools/run_gate.py --minified). The deploy runs the same commands inline in daily.yml (so it never
# depends on a helper file an older commit might lack); tools/test_gated_commit.py fails if the two drift apart.
# A file that doesn't parse stops everything (exit 1); that check runs first, on every code file, home.js and friends.js included.
# MINIFY_STRICT=1 (the local gate): "the code goes out as written" is a failure (exit 3) instead, so a --minified run can't test the plain build.
set -u
W="${1:?usage: bash tools/minify_web.sh <web dir>}"
for f in app.js depth.js relief.js depthwork.js native.js sw.js home.js pages.js friends.js logpage.js boot.js; do node --check "$W/$f" || { echo "::error::$W/$f doesn't parse: nothing deploys until it's fixed"; exit 1; }; done   # v0.18.4: a broken file stops the deploy
M="$(mktemp -d)" && ok=1 || { M=; ok=0; }
if [ "$ok" = 1 ] && ! npx --yes esbuild@0.25.0 "$W/app.js" "$W/depth.js" "$W/relief.js" "$W/depthwork.js" "$W/native.js" --minify-whitespace --minify-syntax --outdir="$M" --log-level=warning; then ok=0; fi
if [ "$ok" = 1 ] && ! npx --yes esbuild@0.25.0 "$W/app.css" --minify --outfile="$M/app.css" --log-level=warning; then ok=0; fi
if [ "$ok" = 1 ]; then for f in "$M"/*.js; do if ! node --check "$f"; then ok=0; fi; done; fi
for f in app.js depth.js relief.js depthwork.js native.js app.css; do [ -s "$M/$f" ] || ok=0; done   # all six or none
if [ "$ok" = 1 ]; then
  wc -c "$W/app.js" "$W/app.css"; cp "$M"/*.js "$M/app.css" "$W/"; wc -c "$W/app.js" "$W/app.css"
  rm -rf "$M"
else
  echo "::warning::Minifying didn't work this time: the code goes out as written"
  [ -n "$M" ] && rm -rf "$M"
  [ "${MINIFY_STRICT:-}" = 1 ] && exit 3
fi
exit 0

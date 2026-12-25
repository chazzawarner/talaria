#!/bin/sh
# Runs the real app in a hidden window against a throwaway workspace: every scenario is run
# through the library, opened and drawn, and must pass or fail as it is meant to. So is a small campaign. Takes about five minutes. Your own runs/ is not touched.
set -e
ui=$(cd "$(dirname "$0")/.." && pwd)
repo=$(dirname "$ui")
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cp -R "$repo/scenarios" "$repo/assets" "$repo/campaigns" "$work"
(cd "$work" && uv run --project "$repo" talaria campaign campaigns/mars_descent.yaml --runs 20 --out runs)
cd "$ui"
npx tauri build --debug --no-bundle
TALARIA_SMOKE=1 TALARIA_ROOT="$work" UV_PROJECT="$repo" perl -e 'alarm 480; exec @ARGV' src-tauri/target/debug/talaria-ui

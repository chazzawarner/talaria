#!/bin/sh
# Runs the real app in a hidden window against a throwaway workspace: every scenario is run
# through the library, opened and drawn, and must pass or fail as it is meant to. Takes about five minutes. Your own runs/ is not touched.
set -e
ui=$(cd "$(dirname "$0")/.." && pwd)
repo=$(dirname "$ui")
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cp -R "$repo/scenarios" "$repo/assets" "$work"
cd "$ui"
npx tauri build --debug --no-bundle
TALARIA_SMOKE=1 TALARIA_ROOT="$work" UV_PROJECT="$repo" perl -e 'alarm 480; exec @ARGV' src-tauri/target/debug/talaria-ui

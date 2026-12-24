#!/bin/sh
# Draws every .drawio file here as docs/images/NAME-light.svg and NAME-dark.svg.
# Needs the draw.io desktop app; on Linux set DRAWIO=drawio.
set -eu
cd "$(dirname "$0")"
app=${DRAWIO:-/Applications/draw.io.app/Contents/MacOS/draw.io}
for file in *.drawio; do
  for theme in light dark; do
    "$app" --export --format svg --theme "$theme" --transparent --border 8 --optimize-svg \
      --output "../images/${file%.drawio}-$theme.svg" "$file"
  done
done

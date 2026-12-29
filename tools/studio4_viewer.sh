#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
prefix="${TMPDIR:-/tmp}/cj-v4-render"
npm install --prefix "$prefix" --ignore-scripts --no-fund --no-audit three@0.180.0 esbuild@0.25.12
NODE_PATH="$prefix/node_modules" "$prefix/node_modules/.bin/esbuild" tools/studio4_viewer.js --bundle --minify --outfile=core/studio4/viewer.min.js
cp "$prefix/node_modules/three/LICENSE" core/studio4/three-LICENSE.txt

#!/usr/bin/env bash
set -eu
mkdir -p build
tool=${YOSYS:-yosys}
if [ "$tool" = yosys ] && ! command -v yosys >/dev/null; then tool=yowasp-yosys; fi
"$tool" -V
script=flow/synth.ys
dest=build
if [ "${1:-}" = compact ]; then
    dest=build/compact
    mkdir -p "$dest"
    script=$dest/synth.ys
    sed -e 's|build/|build/compact/|g' -e '/^hierarchy/i\
chparam -set SPLIT_BLEND 0 camera_top' flow/synth.ys > "$script"
fi
"$tool" -s "$script" > "$dest/synth.log" 2>&1 || { tail -n 40 "$dest/synth.log"; exit 1; }
cat "$dest/check.txt" "$dest/area.txt"

#!/bin/bash
# Crop an icon from a full-resolution claude screenshot and save it as a
# click_image template at HALF scale (what talon's locate() matches against).
#
# Usage: crop_icon.sh <screenshot.png> <x> <y> <w> <h> <out.png>
#   x y w h are in FULL screenshot pixels (e.g. 3024x1964), not the downscaled
#   size the Read tool displays. Multiply displayed coords by the factor Read reports.
#
# Uses macOS sips only (Talon's python has no PIL/OpenCV).
set -euo pipefail
[ $# -eq 6 ] || { echo "Usage: $0 <screenshot.png> <x> <y> <w> <h> <out.png>" >&2; exit 1; }
SRC="$1"; X="$2"; Y="$3"; W="$4"; H="$5"; OUT="$6"
TMP="$(mktemp -t crop_icon).png"
trap 'rm -f "$TMP"' EXIT
sips -c "$H" "$W" --cropOffset "$Y" "$X" "$SRC" --out "$TMP" >/dev/null
sips -z $((H / 2)) $((W / 2)) "$TMP" --out "$OUT" >/dev/null
echo "$OUT ($((W / 2))x$((H / 2)))"

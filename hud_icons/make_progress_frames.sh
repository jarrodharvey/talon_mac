#!/bin/bash
# Render the auto-progress countdown ring frames used by the HUD status icon
# (gaming/helpers/gaming.py: current_auto_progress_hud_state).
# Produces auto_progress_wait_00..32.png (35px) and @2x variants (70px).
# Frame n shows a bright arc filled clockwise from 12 o'clock to n/FRAMES of the ring.
#
# gaming.py registers these (1x + @2x) in the HUD theme itself, so retina screens get the
# @2x file. Saving gaming.py re-registers under fresh names, so re-rendered icons show
# up without restarting Talon.
set -euo pipefail
cd "$(dirname "$0")"

FRAMES=32
GREEN="rgb(46,158,68)"
TRACK="rgba(255,255,255,0.25)"
ARC="rgb(64,156,255)"

render() {  # $1 = frame, $2 = size, $3 = output
    local n=$1 s=$2 out=$3
    local c ring_w r_ring r_body font_pt
    c=$(echo "$s / 2" | bc -l)
    ring_w=$(echo "$s * 0.12" | bc -l)
    r_ring=$(echo "$c - $ring_w / 2 - $s * 0.01" | bc -l)
    r_body=$(echo "$c - $ring_w - $s * 0.03" | bc -l)
    font_pt=$(echo "$s * 0.30" | bc -l)

    local args=(-size "${s}x${s}" xc:none
        -fill "$GREEN" -stroke none -draw "circle $c,$c $c,$(echo "$c - $r_body" | bc -l)"
        -fill none -stroke "$TRACK" -strokewidth "$ring_w" -draw "circle $c,$c $c,$(echo "$c - $r_ring" | bc -l)")

    if [ "$n" -ge "$FRAMES" ]; then
        args+=(-stroke "$ARC" -draw "circle $c,$c $c,$(echo "$c - $r_ring" | bc -l)")
    elif [ "$n" -gt 0 ]; then
        # ImageMagick arcs: 0deg = 3 o'clock, increasing clockwise; start at 12 o'clock (-90)
        local end
        end=$(echo "-90 + 360 * $n / $FRAMES" | bc -l)
        args+=(-stroke "$ARC" -draw "ellipse $c,$c $r_ring,$r_ring -90,$end")
    fi

    args+=(-stroke none -fill white -font "/System/Library/Fonts/Supplemental/Arial Bold.ttf" -pointsize "$font_pt"
        -gravity center -annotate +0+0 "AP" "$out")
    magick "${args[@]}"
}

for n in $(seq 0 $FRAMES); do
    f=$(printf "%02d" "$n")
    render "$n" 35 "auto_progress_wait_${f}.png"
    render "$n" 70 "auto_progress_wait_${f}@2x.png"
done
echo "Rendered $((FRAMES + 1)) frames (+@2x)"

# @2x versions of the static state icons (the 35px originals are kept as-is)
render_static() {  # $1 = colour, $2 = output
    magick -size 70x70 xc:none -fill "$1" -draw "circle 35,35 35,1" \
        -fill white -font "/System/Library/Fonts/Supplemental/Arial Bold.ttf" -pointsize 29 \
        -gravity center -annotate +0+0 "AP" "$2"
}
render_static "$GREEN" "auto_progress_active@2x.png"
render_static "rgb(224,160,32)" "auto_progress_paused@2x.png"
render_static "rgb(128,128,128)" "auto_progress_idle@2x.png"
echo "Rendered static @2x icons"

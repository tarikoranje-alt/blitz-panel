#!/bin/bash
# Ekransız test: ~/ClaudeMini/dev/hl.sh ile gizli gnome-shell açılır, uygulama oraya çizilir.
# Kullanım: dev/test.sh [BP_TEST json]   (ör. '[["wait",60],["shot","/tmp/x.png"],["quit"]]')
# Adımlar: wait N | tab shop|tank | js KOD (arayüzde) | uijs / armorjs KOD (sonucu yazdırır) |
#          rotate 0|1 | shot DOSYA | hide | show | quit
D=$(cd "$(dirname "$0")/.." && pwd)
S=${BP_TEST_DIR:-/tmp/blitz-panel-test}; mkdir -p "$S"
pgrep -f "gnome-shell --headless --virtual-monitor 1280x800" >/dev/null || ~/ClaudeMini/dev/hl.sh restart
export WAYLAND_DISPLAY=wayland-1 BP_LOG=1 BP_DATA=$S/data BP_CACHE=$S/cache
export BP_TEST=${1:-'[["wait",70],["shot","'$S'/shop.png"],["tab","tank"],["js","document.querySelector(\"#tankq\").value=\"is-7\";renderTanks();pick(+document.querySelector(\"#rows .row\").dataset.i)"],["wait",30],["shot","'$S'/tank.png"],["wait",1],["quit"]]'}
timeout 300 python3 "$D/blitz_panel.py" 2> "$S/err.txt" | grep -E "SHOT|UIJS|ARMORJS"
echo "Görüntüler: $S"

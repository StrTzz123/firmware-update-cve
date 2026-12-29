#!/bin/bash
set -euo pipefail
cd "$LAB"
rm -f -- _work/guest/opt/trace-start _work/guest/kmods/overlay.ko
install -m755 out/guest-init-ready.sh _work/guest/init
{ echo '#!/bin/sh'; sed -n '/^ls -l \/dev\/spidev/,$p' out/board-init.sh; } > _work/guest/opt/board-init.sh
chmod 755 _work/guest/opt/board-init.sh

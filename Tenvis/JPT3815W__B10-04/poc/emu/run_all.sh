#!/bin/bash
# B10-04 PoC, end to end (run on the analysis server; nothing here touches a real device):
#   1. unpack the vendor firmware into _work/lab/b4 (read-only source)      extract.sh
#   2. build the lab helpers and forge the packs                              build.sh + ../forge.py
#   3. boot the unmodified vendor rootfs in qemu-system-mipsel (Malta) and send the
#      unauthenticated upgrade requests                                        poc_launch.py upload|live
# Run records are archived under emulation_evidence/glm_run/<mode>/.
set -euo pipefail
cd "$(dirname "$0")" && . ./env.sh
bash "$EMU/extract.sh" >"$O/extract.log" 2>&1
bash "$EMU/build.sh" >"$O/build.log" 2>&1
tail -8 "$O/build.log"
for mode in "${@:-upload live}"; do
    "$PY" -I "$EMU/poc_launch.py" "$mode" --archive "$REPORT/emulation_evidence/glm_run/$mode" | grep -a -v '^\[.*\] \(Server\|Date\|Pragma\|Cache-Control\|Content-\|\t\|<html>\)'
done
pgrep -a qemu-system | grep -c 'B10-04-poc' || echo 'no B10-04 VM left running'

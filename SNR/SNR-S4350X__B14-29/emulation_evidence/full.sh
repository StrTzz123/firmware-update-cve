#!/usr/bin/env bash
set -euo pipefail
bash "$O/overlay.sh" full
"$PY" -u "$O/host-get.py" full >"$O/relay.log" 2>&1 &
helper=$!
bash "$O/vm.sh" full 192 -initrd "$W/full.cpio" -serial "file:$O/guest-full.log" -chardev "socket,id=localget,path=$W/full.sock,server=on,wait=off" -device pci-serial,chardev=localget
wait "$helper" || echo "HTTP relay exited with $?" >>"$O/relay.log"
cat "$O/relay.log"

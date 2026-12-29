#!/bin/bash
set -eu
cd "$O"
# Direct copies of the successful run with the unchanged firmware rc.
for f in console.log netstat.txt host-ss.txt probes.txt probes.stderr entry.txt entry.stderr vm.json qemu.cmd; do
  if test -f "boa2/$f"; then cp "boa2/$f" "$f"; fi
done
(cd "$BASE" && sha256sum -c "$O/sample.sha256")

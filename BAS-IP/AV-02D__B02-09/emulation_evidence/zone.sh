#!/bin/bash
set -euo pipefail
p=_work/system/usr/share/zoneinfo
mkdir -p "$p"
debugfs -R "dump /usr/share/zoneinfo/tzdata $p/tzdata" _work/system.img
chmod 644 "$p/tzdata"
sha256sum "$p/tzdata"

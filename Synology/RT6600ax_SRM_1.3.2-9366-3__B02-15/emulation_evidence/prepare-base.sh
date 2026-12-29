#!/usr/bin/env bash
set -euo pipefail
cd "$W"
xz -dc base/hda1.tgz > hda1.tar
xz -dc base/hda1_us.tgz > us.tar
xz -dc base/hda1_db.tgz > db.tar
"$PY" "$O/build-base.py" | gzip -1 > srm.cpio.gz
ls -lh srm.cpio.gz
(cd rootfs && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum) > "$O/overlay.sha256"

#!/usr/bin/env bash
set -euo pipefail
p=_work/overlay
mkdir -p "$p/lab"
if [ -f "out/$1.init.sh" ]; then install -m 0755 "out/$1.init.sh" "$p/init"; else install -m 0755 out/init.sh "$p/init"; fi
if [ -f "out/$1.observe.sh" ]; then install -m 0755 "out/$1.observe.sh" "$p/lab/observe.sh"; else install -m 0755 out/observe.sh "$p/lab/observe.sh"; fi
if [ -f "out/$1.rc.sh" ]; then
 mkdir -p "$p/etc"; install -m 0755 "out/$1.rc.sh" "$p/etc/rc.sh"
else
 rm -f "$p/etc/rc.sh"
fi
( cd "$p"; find . -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 | gzip -1 > ../tail.cpio.gz )
cat _work/base.cpio.gz _work/tail.cpio.gz > _work/run.cpio.gz

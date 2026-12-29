#!/bin/bash
set -euo pipefail
cd "$B"
url=https://deb.debian.org/debian/pool/main/s/strace/strace_6.1-0.1_armel.deb
echo "$url"
curl -q -fsSL --retry 2 --max-time 55 -o _work/strace.deb "$url"
sha256sum _work/strace.deb
dpkg-deb -x _work/strace.deb _work/tracebase
readelf -d _work/tracebase/usr/bin/strace |grep NEEDED
cp _work/tracebase/usr/bin/strace _work/ram/bin/


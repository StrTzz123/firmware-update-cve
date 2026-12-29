#!/bin/bash
# Extract, verbatim and with file:line prefixes, the decisive lines of the Level-1 full-system QEMU pass
# (emulation_evidence/, Codex 2026-12-29 04:38-04:47 CST) that this report re-uses.
# usage: bash poc/emu/l1_evidence.sh > _work/logs/l1_evidence.txt
cd "$(dirname "$0")/../../emulation_evidence" || exit 1
g() { local d=$1; shift; echo "\$ $d"; "$@" | tr -d '\r'; echo; }
echo "# Level-1 full-system QEMU evidence (emulation_evidence/): verbatim excerpts, file:line prefixed"
g 'grep -nH -e arch -e outcome boot.json' grep -nH -e '"arch"' -e '"outcome"' boot.json
g 'grep -nH INIT: console.init.log' grep -nH 'INIT:' console.init.log
g 'wc -c console.vendor.log; cat qemu.vendor.exit' sh -c 'echo "console.vendor.log: $(wc -c < console.vendor.log) bytes; qemu.vendor.exit=$(cat qemu.vendor.exit) (vendor zImage, 12 s timeout)"'
g 'grep -nH -e runlevel -e "=> not found" -e "loading shared" -e "bdpprog exit" console.log' \
  sh -c 'grep -nH -E "INIT: Entering runlevel|libaacs.so => not found|libbdplus.so => not found|loading shared libraries|\[lab\] bdpprog exit" console.log | sed "s/^\([^:]*:[0-9]*\):\[ *[0-9.]*\] /\1:/"'
g 'grep -o hostfwd_add... run.log' sh -c 'grep -o "hostfwd_add n0 [^=]*" run.log | sed "s/ *$//"'
g 'grep -nH -e ^HTTP/ -e ^Application-URL get-35633-dd.xml.http' grep -nH -E '^HTTP/|^Application-URL' get-35633-dd.xml.http
g 'grep -nH "Recv failure" get-80-root.curl' grep -nH 'Recv failure' get-80-root.curl
g 'grep -nH -e PASS -e ^out -e ^replay- verify.txt' grep -nH -E 'PASS|^out |^replay-' verify.txt

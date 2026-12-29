#!/bin/bash
set -eu
export LC_ALL=C
date -Is
sha256sum sample.fw emu_boot_probe.py
file sample.fw
sed -n '/^Path = /,/^Blocks = /p' "${EVIDENCE:-out}/archive-list.txt"
cat "${EVIDENCE:-out}/metadata.log"
cd _work/rootfs
echo '== File tree (mode, bytes, path, link target) =='
find . -printf '%M %10s %p %l\n' | sort -k3,3
echo '== ELF and runtime dependencies =='
for f in bin/monitor bin/desktop bin/dnake_nvs bin/dnake_talk bin/dnake_media bin/mini_httpd bin/prepare-fs bin/upgrade bin/bas_upd httpd/cgi-bin/main.cgi httpd/cgi-bin/menu.cgi drv/disp.ko; do
    echo
    file "$f"
    readelf -h "$f"
    readelf -l "$f" | grep 'interpreter' || :
    readelf -d "$f" | grep -E 'NEEDED|RPATH|RUNPATH' || :
done
readelf -p .modinfo drv/disp.ko | grep vermagic || :
echo '== App startup script =='
iconv -f GB18030 -t UTF-8 -c bin/init.rc || :
echo '== Device =='
head -n 8 bin/version.json

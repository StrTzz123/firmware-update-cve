#!/usr/bin/env bash
set -e
cd "$B"
sha256sum _work/vendor.cpio _work/zip/*.ubin _work/linux.bin _work/rootfs/html/index.html _work/rootfs/html/desktop/views/{login/login,setup/wizard}.html _work/rootfs/bin/lighttpd _work/rootfs/html/cgi-bin/parentcgi _work/rootfs/etc_ro/rcS _work/rootfs/init emu_boot_probe.py > "$O/components.sha256"

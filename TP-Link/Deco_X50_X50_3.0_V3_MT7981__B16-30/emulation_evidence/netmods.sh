#!/usr/bin/env bash
set -euo pipefail
cd "$W"
url=https://mirrors.tuna.tsinghua.edu.cn/alpine/v3.21/releases/aarch64/netboot/modloop-virt
echo "$url"
curl -q -fsSL --retry 2 --max-time 90 "$url" -o modloop-virt
sha256sum modloop-virt
file modloop-virt
unsquashfs -ls modloop-virt > "$O/module-list.txt"
unsquashfs -p 3 -d modules modloop-virt 'modules/*/modules.dep'

#!/usr/bin/env bash
date -u
uname -srmo
qemu-system-aarch64 --version
python --version
unsquashfs -version 2>&1 |head -1
readelf --version |head -1
curl -q --version | head -1
cpio --version |head -1
python - <<'PY'
from importlib.metadata import version
for name in ('ubi-reader','binwalk'):
    try: print(name,version(name))
    except Exception: pass
PY
printf 'kernel download base: https://deb.debian.org/debian/dists/bookworm/main/installer-arm64/current/images/\n'

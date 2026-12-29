#!/usr/bin/env bash
set -eu
# Virtual front-end for the LAN. The additional links have no host attachment.
python - "$1/lab/entry.sh" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1])
s=p.read_text()
a=s.index('ip link set eth0 up')
b=s.index('ip addr show',a)
s=s[:a]+'''for nic in /sys/class/net/eth*; do
    if [ "$(cat "$nic/address")" = "52:54:00:08:03:01" ]; then
        lan=${nic##*/}
        ip link set "$lan" name br0
        if [ "$lan" != eth5 ] && [ -e /sys/class/net/eth5 ]; then
            ip link set eth5 name "$lan"
        fi
        break
    fi
done
ip link set br0 up
echo '[lab] br0 is a renamed virtio NIC; the firmware assigns the LAN address'
'''+s[b:]
p.write_text(s)
PY

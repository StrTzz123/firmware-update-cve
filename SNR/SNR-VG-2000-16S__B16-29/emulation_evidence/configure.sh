#!/bin/bash
set -euo pipefail
cd "$LAB"
install -m644 out/network.cfg _work/guest/flash/scripts/network.cfg
echo 'eth0 eth0' > _work/guest/etc/ifcfg.conf
install -m755 out/guest-init.sh _work/guest/init

#!/bin/sh
# PoC backdoor planted in the initrd root filesystem image (attacker-controlled)
echo "[PoC] backdoor executed from /etc/rc.d/poc_backdoor.sh" > /tmp/poc_backdoor_marker

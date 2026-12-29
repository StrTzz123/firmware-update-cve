#!/bin/sh
# Lab helper (not vendor code). An on-path attacker makes the camera's download host name reach the
# attacker's machine (DNS / ARP spoofing). The lab equivalent is a hosts entry that resolves the vendor
# download host to the stand-in server (the QEMU user-network host address 10.0.2.2, where the server
# listens on port 80 of the route-less network namespace the VM runs in).
# The eth0 address is the one the QEMU user network forwards TCP 80 from (10.0.2.15).
ifconfig eth0 10.0.2.15 netmask 255.255.255.0 up
echo "10.0.2.2 download.acti.com" > /etc/hosts
echo "hosts: files dns" > /etc/nsswitch.conf
echo "[lab] eth0: $(ifconfig eth0 | grep 'inet addr' | tr -s ' \t' ' ')"
echo "[lab] route: $(route -n | grep -v '^Kernel' | grep -v '^Destination' | tr -s ' \t' ' ' | tr '\n' ';')"
echo "[lab] /etc/hosts          : $(cat /etc/hosts)"
echo "[lab] /etc/nsswitch.conf  : $(cat /etc/nsswitch.conf)"
echo "[lab] FW_INDEX_URL (etc/default/default.conf): $(grep '^FW_INDEX_URL' /etc/default/default.conf)"
echo "### NET-DONE-1"

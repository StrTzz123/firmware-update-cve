#!/bin/sh
# In-guest observer, stage "poc" (B13-23, telnet.gch).  Lab prerequisites needed to run the vendor userland
# on the generic QEMU virt board: rcS without the board-driver scripts (see prepare.py), a stand-in for the
# per-device data of /dev/mtd10 (the real rcS extracts it with "fw_flashing -x /dev/mtd10") and a "board
# view" chroot with a GPON ponmode file (see board.sh).  The UNMODIFIED vendor /bin/httpd is then started.
# The HTTP probes are sent from the host (curl through hostfwd, no cookie) between the two markers.
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
echo "=== B13 netfilter stand-in: iptables/ip6tables exit 0 (generic kernel has no filter/nat tables) ==="
for b in iptables ip6tables; do printf '#!/bin/sh\nexit 0\n' > /bin/$b.stub; chmod 755 /bin/$b.stub; mv -f /bin/$b.stub /bin/$b; done
n=0
while [ $n -lt 40 ]; do
	if [ -f /lab/board-ready ] && pidof pc >/dev/null; then break; fi
	sleep 2
	n=$((n+1))
done
echo "=== B13 pc wait loops=$n uptime=$(cat /proc/uptime) ==="
pidof pc
chroot /lab/view /bin/cat /proc/capability/ponmode
sleep 5
CFG=/var/tmp/cdt_custom.config
echo "=== B13 cdt_custom.config before stand-in ==="
ls -la $CFG
{
for k in 00010006 00010007 00010008 00010009 00010010 00010011 00010012 00010013 00010014 00010018 \
         00030003 00030005 00030006 00030007 00030009 00030010 00030011 00030012 00030014 00030015 \
         00030016 00030017 00030020 00030030 00030031 00030032 00030041 00030042 \
         00040001 00040002 00040003 00040004 00040005 00040006 00040007 00040008 00040009 00040010 \
         00040011 00040012 00050000 00050001 00050002 00050003 00050004 00050005 00050007 00050008 \
         00050009 00060001 00060011 00060101 00060201 00060301 00060401 00060402 00060403 00060404 \
         00060405 00060406 00060407 00060408 00060409 00070001 00070101; do echo "0x$k=0x00000000,"; done
echo "0x00030008=0x05600000,"
} > $CFG
echo "=== B13 cdt_custom.config stand-in planted: $(wc -l < $CFG) keys ==="
echo 1 > /proc/sys/net/ipv4/ip_nonlocal_bind
echo 1 > /proc/sys/net/ipv6/bindv6only
echo "=== B13 vendor httpd (unmodified /bin/httpd, sha256 below) inside board view ==="
sha256sum /bin/httpd /home/httpd/telnet.gch /home/httpd/public/index.gch
/bin/ip addr add 192.168.101.1/24 dev eth0 2>&1
cd /lab/view/home/httpd
chroot /lab/view /bin/httpd &
HPID=$!
sleep 12
if kill -0 $HPID 2>/dev/null; then echo "B13 httpd (pid $HPID) running"; else echo "B13 httpd exited"; fi
cd /
echo "=== B13 netstat -lnt (httpd listeners) ==="
netstat -lnt
echo "=== STATE before PoC ==="
netstat -lntp 2>/dev/null | grep -v '^Active'
echo "telnetd pid(s): [$(pidof telnetd)]"
echo "=== PROBE poc ==="
sleep 40
echo "=== STATE after PoC ==="
netstat -lntp 2>/dev/null | grep -v '^Active'
echo "telnetd pid(s): [$(pidof telnetd)]"
echo "=== B13 vendor telnetd started by hand (reads TS_Enable/Wan_Enable/Lan_Enable) ==="
cd /lab/view/home/httpd && chroot /lab/view /bin/telnetd > /dev/null 2>&1 &
sleep 8
echo "telnetd pid(s): [$(pidof telnetd)]"
netstat -lntp 2>/dev/null | grep -v '^Active'
echo "=== ENDNET poc ==="
ps | grep -v ' \[' | head -30
echo "=== B13 DONE ==="
sleep 20

#!/usr/bin/env bash
# B10-24 static evidence: prints the commands and their real output against the extracted
# vendor rootfs (read-only).   usage: bash static_evidence.sh <extracted_rootfs>
set -u
R="${1:?extracted rootfs path}"
export PATH="$HOME/.conda/envs/iotverify/bin:$PATH"
cd "$R" || exit 2
run(){ echo; echo "\$ $*"; "$@"; }
lines(){ echo; echo "\$ awk 'NR>=$1 && NR<=$2 {printf \"%4d\\t%s\\n\", NR, \$0}' $3"; awk -v a="$1" -v b="$2" 'NR>=a && NR<=b {printf "%4d\t%s\n", NR, $0}' "$3" | tr -d '\r'; }
echo "# cwd: <extracted SquashFS of WAP-8123-V2-S-Build20230824175049-EN.ubin, offset 0, 11086622 bytes)"
echo "## 1. hard-coded root password, re-applied by S98configinit on every boot"
lines 5 5 etc/init.d/configinit
lines 35 35 etc/init.d/configinit
run ls -l etc/rc.d/S98configinit
lines 18 20 usr/sbin/chpasswd.sh
echo; echo "\$ head -1 etc/shadow        # as shipped: empty root password"; head -1 etc/shadow
echo; echo "## 2. telnetd: started by 'systemconf init', enabled in the default configuration"
lines 66 66 etc/init.d/configinit
echo; echo "\$ strings -a -t x -n 4 usr/sbin/systemconf | grep -n telnetd    # file offset, +0x400000 = vaddr"
strings -a -t x -n 4 usr/sbin/systemconf | grep -n telnetd
lines 14 14 etc_ro/defconfig/def_misc.conf
lines 14 14 etc_ro/factoryconfig/def_misc.conf
echo; echo "## 3. invalid-MAC branch of S98configinit: root shell without any login"
lines 42 42 etc/init.d/configinit
lines 51 54 etc/init.d/configinit
echo; echo "## 4. update chain: size check only, no signature, then raw mtd write"
lines 76 87 lib/upgrade/ioe.sh
lines 214 214 lib/upgrade/ioe.sh
lines 186 195 sbin/sysupgrade
echo; echo "\$ strings -a -t x -n 2 www/cgi-bin/parentcgi | grep -E '^ *(6f38|6f3c|6f58|6f6c) '   # web upload"
strings -a -t x -n 2 www/cgi-bin/parentcgi | grep -E '^ *(6f38|6f3c|6f58|6f6c) '
echo; echo "\$ grep -rlE 'RSA_verify|ucert|fwtool|usign|signify' etc lib/upgrade sbin bin www | wc -l"
grep -rlE 'RSA_verify|ucert|fwtool|usign|signify' etc lib/upgrade sbin bin www | wc -l

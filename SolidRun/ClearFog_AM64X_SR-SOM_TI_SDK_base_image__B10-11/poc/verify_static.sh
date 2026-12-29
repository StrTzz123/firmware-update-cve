#!/usr/bin/env bash
# verify_static.sh <extracted_rootfs> <boot_partition_dir>
# Re-prints the static evidence of the B10-11 report from an extraction of the firmware
# (rootfs = p2 of the .wic via `debugfs -R "rdump / <dir>"`, boot = p1 via 7z). Read-only.
R="${1:?extracted rootfs}"; B="${2:?boot partition dir}"
echo "# fw: tisdk-base-image-am64xx-sr-som.rootfs.wic.xz  sha256 3cc420b4952a7ea6f5745a48c90b47f47a9ee47fa6595ceb8d29e7ff366f44a4"
echo "# p2 ext4 (label 'root') -> $R ; p1 FAT16 (label 'boot') -> $B"
echo
echo '$ grep -n "" $R/etc/shadow | head -n 1'
grep -n '' "$R/etc/shadow" | head -n 1
echo '$ awk -F: '\''$2==""{print "empty password field: " $1}'\'' $R/etc/shadow'
awk -F: '$2==""{print "empty password field: " $1}' "$R/etc/shadow"
echo '$ grep -n "pam_unix" $R/etc/pam.d/common-auth; grep -n "common-auth" $R/etc/pam.d/login $R/etc/pam.d/dropbear'
grep -n 'pam_unix' "$R/etc/pam.d/common-auth" | sed "s#$R/##"; grep -n 'common-auth' "$R/etc/pam.d/login" "$R/etc/pam.d/dropbear" | sed "s#$R/##"
echo '$ cat -A $R/etc/default/dropbear'
cat -A "$R/etc/default/dropbear"
echo '$ grep -n -E "ExecStart|EnvironmentFile" $R/usr/lib/systemd/system/dropbear@.service'
grep -n -E 'ExecStart|EnvironmentFile' "$R/usr/lib/systemd/system/dropbear@.service" | sed "s#$R/##"
echo '$ strings -t x $R/usr/sbin/dropbearmulti | grep -E "blank password|Allow blank|dropbear_20"'
strings -t x "$R/usr/sbin/dropbearmulti" | grep -E 'blank password|Allow blank|dropbear_20'
echo
echo '$ ls -l $R/etc/systemd/system/sockets.target.wants/dropbear.socket $R/etc/systemd/system/multi-user.target.wants/telnetd.service'
ls -l "$R/etc/systemd/system/sockets.target.wants/dropbear.socket" "$R/etc/systemd/system/multi-user.target.wants/telnetd.service" | sed "s#$R/##g"
echo '$ grep -n -E "ListenStream|Accept" $R/usr/lib/systemd/system/dropbear.socket'
grep -n -E 'ListenStream|Accept' "$R/usr/lib/systemd/system/dropbear.socket" | sed "s#$R/##"
echo '$ grep -n ExecStart $R/usr/lib/systemd/system/telnetd.service'
grep -n ExecStart "$R/usr/lib/systemd/system/telnetd.service" | sed "s#$R/##"
echo '$ ls -l $R/usr/sbin/telnetd $R/usr/bin/login'
ls -l "$R/usr/sbin/telnetd" "$R/usr/bin/login" | sed "s#$R/##g"
echo '$ strings -t x $R/usr/bin/busybox.nosuid | grep -E "/bin/login|telnetd"'
strings -t x "$R/usr/bin/busybox.nosuid" | grep -E '/bin/login|telnetd'
echo '$ grep -c "^pts/" $R/etc/securetty; grep -n "^pts/" $R/etc/securetty | tail -n 5'
grep -c '^pts/' "$R/etc/securetty"; grep -n '^pts/' "$R/etc/securetty" | tail -n 5
echo '$ wc -c $R/etc/iptables/iptables.rules $R/etc/iptables/ip6tables.rules'
wc -c "$R/etc/iptables/iptables.rules" "$R/etc/iptables/ip6tables.rules" | sed "s#$R/##g" | head -n 2
echo
echo '$ grep -n "" $R/etc/opkg/opkg.conf | sed -n "21,22p"; grep -c "http://lcpd.itg.ti.com" $R/etc/opkg/base-feeds.conf; grep -c "^https" $R/etc/opkg/base-feeds.conf'
grep -n '' "$R/etc/opkg/opkg.conf" | sed -n '21,22p'; grep -c 'http://lcpd.itg.ti.com' "$R/etc/opkg/base-feeds.conf"; grep -c '^https' "$R/etc/opkg/base-feeds.conf" || true
echo '$ strings $R/usr/bin/opkg | grep -ciE "gpg|signature|opkg-key"; strings -t x $R/usr/bin/opkg | grep -E "md5sum|force-checksum"'
strings "$R/usr/bin/opkg" | grep -ciE 'gpg|signature|opkg-key' || true; strings -t x "$R/usr/bin/opkg" | grep -E 'md5sum|force-checksum'

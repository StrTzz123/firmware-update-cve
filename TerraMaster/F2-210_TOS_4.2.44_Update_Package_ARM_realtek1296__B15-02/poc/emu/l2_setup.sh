#!/bin/bash
# B15-02 Level-2 jail builder: a private writable copy of the TOS 4.2.44 rootfs becomes "/"
# of a bubblewrap jail; vendor aarch64 programs run under qemu-aarch64 (user mode).
# usage: l2_setup.sh <_work>
set -euo pipefail
W="$1"; R="$W/rootfs"; J="$W/l2/jail"
rm -rf "$W/l2/jail"; mkdir -p "$W/l2"
cp -a "$R" "$J"
# the package as the web layer would have unpacked it (tampered package built by mk_poc.py)
rm -rf "$J/etc/base/update"; mkdir -p "$J/etc/base/update"
cp -a "$W/poc/pkg/." "$J/etc/base/update/"
# runtime directories that the vendor TOS creates on a real device but are not in the package
mkdir -p "$J/etc/sc.d" "$J/tmp/databack" "$J/lab/bin" "$J/lab/bb" "$J/lab/hostlib" "$J/lab/img"
cp "$W"/poc/img/*.img "$J/lab/img/"
# /bin/sh: host dash behind a logging wrapper (the host has no binfmt_misc for aarch64)
rm -f "$J/bin/sh"
printf '#!/bin/dashlog\necho "sh $*" >> /lab/trace.log\nexec /bin/dashlog "$@"\n' > "$J/bin/sh"
# stand-in for `uname`: the emulation host kernel is not the vendor kernel. These are the
# values of the vendor kernel the genuine package is built for (root/.kernel, kernel_version).
cat > "$J/lab/bin/uname" <<'EOF'
#!/bin/sh
case "$1" in
  -m) echo aarch64 ;;
  -r) echo 4.4.18-g8bcbd8a-dirty ;;
  -v) echo "#1235 SMP PREEMPT Mon Mar 25 09:00:00 CST 2024" ;;
  *) echo "Linux nas 4.4.18-g8bcbd8a-dirty #1235 SMP PREEMPT aarch64" ;;
esac
EOF
printf '#!/bin/sh\necho "service $*" >> /lab/trace.log\nexit 0\n' > "$J/lab/bin/service"
printf '#!/bin/sh\necho "kill $*" >> /lab/trace.log\nexit 0\n' > "$J/lab/bin/kill"
# trampolines: vendor busybox applets (aarch64) started through qemu-aarch64
for a in awk basename cat chgrp chmod chown cp cut date dd df du echo expr free grep head \
         hexdump id killall ls md5sum mkdir sha256sum mv pidof pgrep ps readlink rm sed sleep stat sync \
         tar touch tr uname wc which xargs; do
  printf '#!/bin/sh\nexec /usr/bin/qemu-aarch64 /bin/busybox %s "$@"\n' "$a" > "$J/lab/bb/$a"
done
chmod 755 "$J/bin/sh" "$J"/lab/bin/* "$J"/lab/bb/*
# post-install observation script and the expected image hashes it prints
cp "$W/l2/after2.sh" "$J/lab/after2.sh"; chmod 755 "$J/lab/after2.sh"
{ echo "sha256 of genuine image (package tmp/firmware_1g.img): $(sha256sum "$R/tmp/firmware_1g.img" | cut -c1-64)"
  echo "sha256 of attacker image (poc/img/fw_tampered_rehash.img): $(sha256sum "$W/poc/img/fw_tampered_rehash.img" | cut -c1-64)"
} > "$J/lab/img/sha.txt"
rm -f "$J/lab/bb/uname"            # the stand-in in /lab/bin wins
echo "jail ready: $J ($(find "$J" | wc -l) entries)"

#!/usr/bin/env bash
# Same jail as run_user.sh, but with qemu -strace, and WITHOUT a PID namespace: bwrap would kill every process
# of the sandbox when the CGI parent exits, and the interesting part is the forked child of fmupload.cgi
# (close 0/1/2 -> sleep 5 -> system("prepare_upgrade") -> find_mtd_by_name("Uimage") -> open("/dev/mtdN")).
# The child can only fail in the jail (no /proc, no /dev/mtd*, unprivileged user namespace); kill(1, SIGTERM)
# is only reachable after a successful write() to the MTD device.
# usage: run_user_trace.sh <rootfs> <outdir> <image.bin> <label>
set -u
rootfs=$1; out=$2; img=$3; label=$4
BL='multipart/form-data; boundary=----PoCboundary'
body="$img.body"
clen=$(stat -c %s "$body")
bwrap --unshare-user --unshare-ipc --unshare-uts --unshare-cgroup --unshare-net --new-session \
  --ro-bind "$rootfs" / \
  --tmpfs /etc --ro-bind "$rootfs/ro/etc/version" /etc/version \
  --tmpfs /tmp --tmpfs /var \
  --dev /dev \
  --bind "$out" /mnt \
  --ro-bind /usr/bin/qemu-mipsel /tmp/qemu-mipsel \
  --chdir /web/cgi-bin \
  --unsetenv PATH --setenv PATH /bin:/sbin:/usr/bin:/usr/sbin \
  --setenv HOME / --setenv REQUEST_METHOD POST --setenv REQUEST_URI /goform/formUpload \
  --setenv CONTENT_TYPE "$BL" --setenv HTTP_CONTENT_LENGTH "$clen" --setenv QUERY_STRING submit-url=/tlaccept.html \
  --setenv REDIRECT_STATUS 200 --setenv GATEWAY_INTERFACE CGI/1.1 --setenv SERVER_PROTOCOL HTTP/1.1 \
  --setenv REMOTE_ADDR 192.168.1.99 \
  /tmp/qemu-mipsel -strace -D /mnt/$label.strace -L / -E PATH=/bin:/sbin:/usr/bin:/usr/sbin /web/cgi-bin/fmupload.cgi \
  < "$body" > "$out/$label.txt" 2> "$out/$label.stderr"
rc=$?
sleep 8   # let the orphaned CGI child finish its sleep(5) and its flash-stage attempt
echo "cgi_parent_exit=$rc image=$(basename "$img") HTTP_CONTENT_LENGTH=$clen" > "$out/$label.rc"
echo "== $label: $(cat "$out/$label.rc")"
cat "$out/$label.txt"
echo

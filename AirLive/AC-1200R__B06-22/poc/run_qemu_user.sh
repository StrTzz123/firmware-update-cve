#!/usr/bin/env bash
# B06-22 step 4 (Level 2, qemu-user): run the vendor web/cgi-bin/fmupload.cgi unmodified under qemu-mipsel
# inside a bubblewrap jail whose / is the vendor rootfs (read-only). No /proc, no MTD device: the flash stage
# can only fail, never write. PID namespace is unshared, so kill(1,...) cannot reach any host process.
# usage: run_user.sh <rootfs> <outdir> <image.bin> <label>      (writes <outdir>/<label>.{txt,stderr,rc})
set -u
rootfs=$1; out=$2; img=$3; label=$4
BL='multipart/form-data; boundary=----PoCboundary'
body="$img.body"
clen=$(stat -c %s "$body")
t0=$(date +%s%N)
bwrap --unshare-all --die-with-parent --new-session \
  --ro-bind "$rootfs" / \
  --tmpfs /etc --ro-bind "$rootfs/ro/etc/version" /etc/version \
  --tmpfs /tmp --tmpfs /var \
  --dev /dev \
  --ro-bind /usr/bin/qemu-mipsel /tmp/qemu-mipsel \
  --chdir /web/cgi-bin \
  --unsetenv PATH --setenv PATH /bin:/sbin:/usr/bin:/usr/sbin \
  --setenv HOME / --setenv REQUEST_METHOD POST --setenv REQUEST_URI /goform/formUpload \
  --setenv CONTENT_TYPE "$BL" --setenv HTTP_CONTENT_LENGTH "$clen" --setenv QUERY_STRING submit-url=/tlaccept.html \
  --setenv REDIRECT_STATUS 200 --setenv GATEWAY_INTERFACE CGI/1.1 --setenv SERVER_PROTOCOL HTTP/1.1 \
  --setenv REMOTE_ADDR 192.168.1.99 \
  /tmp/qemu-mipsel -L / -E PATH=/bin:/sbin:/usr/bin:/usr/sbin /web/cgi-bin/fmupload.cgi \
  < "$body" > "$out/$label.txt" 2> "$out/$label.stderr"
rc=$?
t1=$(date +%s%N)
echo "exit=$rc ms=$(( (t1 - t0) / 1000000 ))" > "$out/$label.rc"
echo "== $label: image=$(basename "$img") HTTP_CONTENT_LENGTH=$clen $(cat "$out/$label.rc")"
cat "$out/$label.txt"
echo "-- stderr --"; cat "$out/$label.stderr"

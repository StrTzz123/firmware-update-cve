#!/usr/bin/env bash
# emu_cgi.sh - Level 2 (qemu-arm user mode) check of the unmodified vendor upload CGI
# /var/www/fw_upgrade/lumens_update.cgi of the Marshall/Lumens CV620 firmware.
#
# The CGI is run the way the vendor boa runs it for "POST /fw_upgrade/lumens_update.cgi":
# boa spools the request body to <dir>/boa-temp.XXXXXX, exports TMP_FILE_NAME=<that path>
# and hands the spooled file to the CGI on stdin (boa strings: "%s/boa-temp.XXXXXX",
# "TMP_FILE_NAME"). The CGI is given ONLY the standard CGI variables of such a request:
# no HTTP_AUTHORIZATION, no HTTP_COOKIE, no REMOTE_USER. The jail has the vendor rootfs
# read-only at / and a private /tmp with an empty /tmp/fwBin.
#
# usage: emu_cgi.sh <vendor-rootfs> <qemu-arm-static> <image-file> <workdir>
set -u
ROOTFS="$1"; QEMU="$2"; IMG="$3"; W="$4"
B='----PoCBoundary1234'
run_case() {
    name="$1"
    rm -rf -- "$W/jail"; mkdir -p "$W/jail/tmp/fwBin" "$W/jail/proc" "$W/jail/mnt"
    cp "$QEMU" "$W/jail/mnt/qemu-arm"
    spool="$W/jail/tmp/fwBin/boa-temp.poc123"
    {
        printf '%s\r\n' "--$B"
        printf '%s\r\n' "Content-Disposition: form-data; name=\"files[]\"; filename=\"$name\""
        printf '%s\r\n' 'Content-Type: application/octet-stream'
        printf '%s\r\n' ''
        cat "$IMG"
        printf '%s\r\n' "--$B--"
    } > "$spool"
    LEN=$(wc -c < "$spool")
    echo "### POST /fw_upgrade/lumens_update.cgi, file part filename=\"$name\" ($LEN byte body; no Authorization header, no cookie)"
    bwrap --die-with-parent --new-session --unshare-ipc --unshare-net --unshare-pid \
      --ro-bind "$ROOTFS" / --dev /dev --ro-bind "$W/jail/mnt" /mnt --ro-bind "$W/jail/proc" /proc \
      --bind "$W/jail/tmp" /tmp --chdir /var/www/fw_upgrade --clearenv \
      --setenv REQUEST_METHOD POST --setenv CONTENT_TYPE "multipart/form-data; boundary=$B" \
      --setenv CONTENT_LENGTH "$LEN" --setenv REQUEST_URI /fw_upgrade/lumens_update.cgi \
      --setenv REMOTE_ADDR 192.168.1.100 --setenv SERVER_PROTOCOL HTTP/1.1 \
      --setenv TMP_FILE_NAME /tmp/fwBin/boa-temp.poc123 \
      -- /mnt/qemu-arm -strace -L / ./lumens_update.cgi < "$spool" > "$W/trace.txt" 2>&1
    echo "### CGI response (stdout):"
    tr -d '\r' < "$W/trace.txt" | command grep -E 'cgiContentLengthString' | sed 's/^[0-9]* write(1,[^)]*)//'
    echo "### decisive syscalls (qemu-arm -strace):"
    # consecutive identical read(0, ...) calls are collapsed: "[x N]"
    tr -d '\r' < "$W/trace.txt" | command grep -E '^[0-9]+ (read\(0|rename|unlink|chmod|exit_group)' | sed 's/^[0-9]* //' \
      | awk '{ if ($0 == prev && $1 == "read(0,0x16008,256)") { n++; next } if (n) { print "    " prev "   [x " n "]"; n = 0 } if ($1 == "read(0,0x16008,256)") { print; prev = $0 } else print } END { if (n) print "    " prev "   [x " n "]" }'
    echo "### /tmp/fwBin afterwards:"
    ls -l "$W/jail/tmp/fwBin" | tail -n +2 | awk '{print "    " $1, $5, $NF}'
    echo
}
run_case "$(basename "$IMG")"
run_case 'poc.bin'

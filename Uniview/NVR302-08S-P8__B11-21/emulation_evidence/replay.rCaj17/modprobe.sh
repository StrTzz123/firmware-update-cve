#!/bin/sh
# Minimal, guest-only module loader for this initramfs. Missing modules return an error.
for arg in "$@"; do
    case "$arg" in -*) continue ;; *) name=$arg; break ;; esac
done
case "$name" in ''|*[!a-zA-Z0-9_-]*) exit 1 ;; esac
for m in /b11/"$name".ko /lib/modules/"$(/bin/uname -r)"/"$name".ko; do
    if [ -r "$m" ]; then exec /sbin/insmod "$m"; fi
done
echo "B11 modprobe: missing $name" >>/b11/loader.log
exit 1

#!/bin/sh
# Private filesystem view for pc and the web executables. The observer keeps the kernel's /proc.
set -e
B=/lab/view
mkdir -p "$B"/proc/capability "$B"/realproc
for path in /*; do
    case "$path" in
        /lab|/proc) continue;;
        /tmp|/temp) ln -s var/tmp "$B$path";;
        /init|/linuxrc) continue;;
        *) if [ -d "$path" ]; then
            mkdir -p "$B$path"
            mount -o bind "$path" "$B$path"
        fi;;
    esac
done
for path in /dev/pts /run/lock /run/shm /usr/cpkTmp; do
    mount -o bind "$path" "$B$path"
done
mount -o bind /proc "$B"/realproc
for path in /proc/*; do
    nm=${path##*/}
    case "$nm" in [0-9]*|capability) continue;; esac
    ln -s "/realproc/$nm" "$B/proc/$nm"
done
ln -s /realproc/1 "$B/proc/1"
echo 'ponmode: 8' > "$B/proc/capability/ponmode"
echo "=== B13 Guest board value ==="
chroot "$B" /bin/cat /proc/capability/ponmode
touch /lab/board-ready

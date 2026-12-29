#!/usr/bin/env bash
set -euo pipefail
mode=$1
d="$W/overlay-$mode"
mkdir -p "$d/etc/systemd/system/multi-user.target.wants"
cp "$O/observe.sh" "$d/b14-observe"
chmod 0755 "$d/b14-observe"
cat > "$d/etc/systemd/system/b14-observe.service" <<'UNIT'
[Unit]
Description=B14-29 guest boot observations
Before=dcn.service
After=basic.target

[Service]
Type=simple
ExecStart=/bin/sh /b14-observe
StandardOutput=tty
StandardError=tty
UNIT
chmod 0644 "$d/etc/systemd/system/b14-observe.service"
ln -s ../b14-observe.service "$d/etc/systemd/system/multi-user.target.wants/b14-observe.service"
if [[ "$mode" != observe ]]; then
  bash "$O/storage.sh" "$d" "$mode"
fi
if [[ "$mode" == full ]]; then bash "$O/extend.sh" "$d"; fi
( cd "$d"; find . -mindepth 1 ! -type d -print0 | cpio -o --null -H newc --owner=0:0 ) > "$W/$mode.cpio"

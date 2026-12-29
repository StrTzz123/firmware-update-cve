#!/usr/bin/env bash
set -eu
sed -i -E '/[[:space:]]proc[[:space:]]/s/defaults/rw/' "$1/etc/fstab"
sed -i 's/10\.0\.2\.15/192.168.1.245/' "$1/lab-init"

#!/bin/sh
for arg in "$@"; do case "$arg" in -*) continue ;; *) name=$arg; break ;; esac; done
echo "B11 modprobe: missing $name" >>/b11/loader.log
exit 1

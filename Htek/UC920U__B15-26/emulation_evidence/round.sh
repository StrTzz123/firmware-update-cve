#!/usr/bin/env bash
set -eu
for run in "$@"; do
  case "$run" in
    framebuffer|simplefb|romres|compat|compat-wire|compat-http) "$PY" out/framebuffer.py "$run" > "out/$run-dtb.log" 2>&1 ;;
  esac
  "$PY" out/mkinit.py "$run"
  "$PY" out/qemu.py "$run"
done

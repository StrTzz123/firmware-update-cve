#!/usr/bin/env bash
set -eu
cd "$HOME/lab_runs/B05-10"
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
export PYTHONDONTWRITEBYTECODE=1
export TMPDIR="$PWD/_work/tmp" XDG_CONFIG_HOME="$PWD/_work/config" XDG_CACHE_HOME="$PWD/_work/cache"
mkdir -p "$TMPDIR" "$XDG_CONFIG_HOME" "$XDG_CACHE_HOME"
record() {
  local rc=0
  printf '\n$ '; printf '%q ' "$@"; echo
  "$@" || rc=$?
  echo "[exit $rc]"
}
{
  date -Is
  record wipefs --no-act sample.fw
  record dumpe2fs -h sample.fw
  record python out/check_disk.py sample.fw
  record ubireader_display_info sample.fw
  record uefi-firmware-parser --test sample.fw
  record sha256sum -c out/sample.sha256
} > out/disk-check.log 2>&1

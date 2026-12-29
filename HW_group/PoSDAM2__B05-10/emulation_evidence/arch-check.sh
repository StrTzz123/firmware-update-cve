#!/usr/bin/env bash
set -eu
cd "$HOME/lab_runs/B05-10"
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
export PYTHONDONTWRITEBYTECODE=1
export TMPDIR="$PWD/_work/tmp" XDG_CONFIG_HOME="$PWD/_work/config" XDG_CACHE_HOME="$PWD/_work/cache"
mkdir -p "$TMPDIR" "$XDG_CONFIG_HOME" "$XDG_CACHE_HOME"
{
  date -Is
  echo '$ timeout 300s binwalk -Y sample.fw'
  rc=0
  timeout 300s binwalk -Y sample.fw || rc=$?
  echo "[exit $rc]"
  date -Is
} > out/arch-check.log 2>&1

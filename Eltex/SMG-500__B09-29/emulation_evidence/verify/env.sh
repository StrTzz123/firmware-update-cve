#!/bin/bash
set -euo pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B09-29"
export B=$PWD S=$PWD/out/verify
export O=${O:-$S} W=${W:-$B/_work}
export TZ=UTC LC_ALL=C PYTHONDONTWRITEBYTECODE=1 TMPDIR="$W/tmp" XDG_CACHE_HOME="$W/cache" XDG_CONFIG_HOME="$W/config" PYTHONNOUSERSITE=1
export PY=$HOME/.conda/envs/iotverify/bin/python
ulimit -c 0

#!/usr/bin/env bash
# ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B04-25/out/commands.sh'
# Replay the same four serial attempts. New results go into out/replay-XXXXXXXX.
set -euo pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
export PYTHONDONTWRITEBYTECODE=1
cd "$HOME/lab_runs/B04-25"
[[ ! -L out && ! -L out/scripts ]]
exec python -B out/scripts/scoped.py bash out/scripts/replay.sh

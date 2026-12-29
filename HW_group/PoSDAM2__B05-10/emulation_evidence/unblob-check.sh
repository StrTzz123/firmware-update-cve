#!/usr/bin/env bash
# Reproduce the independent scan. All extra software is installed into _work/lib.
set -euo pipefail
cd "$HOME/lab_runs/B05-10"
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
export PYTHONDONTWRITEBYTECODE=1 PIP_DISABLE_PIP_VERSION_CHECK=1
base=$PWD
work=$base/_work
out=$base/out
export TMPDIR=$work/tmp XDG_CONFIG_HOME=$work/config XDG_CACHE_HOME=$work/cache HOME=$work/home
mkdir -p "$TMPDIR" "$XDG_CONFIG_HOME" "$XDG_CACHE_HOME" "$HOME" "$work/unblob"
if [[ ! -x "$work/lib/bin/unblob" ]]; then
  python -m pip install --only-binary=:all: --no-cache-dir --no-input --no-compile --timeout 6 --retries 1 -t "$work/lib" unblob==26.11.26 > "$work/install.txt" 2>&1
fi
grep -E '^(ERROR: pip|cle |Successfully installed )' "$work/install.txt" > "$out/unblob-install.txt" || :
export PYTHONPATH=$work/lib
export PATH=$work/lib/bin:$PATH
cd "$work"
{
  date -Is
  unblob --version
  rc=0
  unblob --skip-extraction -p 1 -d 1 -e "$work/unblob" --log "$work/unblob.log" --report "$work/unblob.json" "$base/sample.fw" || rc=$?
  echo "[exit $rc]"
  echo '--- Files under _work/unblob ---'
  find "$work/unblob" -mindepth 1 -printf '%y %s %P %l\n' | LC_ALL=C sort
  date -Is
} > "$out/unblob-check.log" 2>&1
for name in unblob.json unblob.log; do
  if [[ -f "$work/$name" ]]; then cp "$work/$name" "$out/$name"; fi
done
exit "$rc"

export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B08-19" || exit 1
if [ "${B08_REPLAY:-0}" = 1 ]; then cd _work || exit 1; fi
BASE="$PWD"
export BASE
export TMPDIR="$BASE/_work/tmp" TMP="$BASE/_work/tmp" TEMP="$BASE/_work/tmp" XDG_CACHE_HOME="$BASE/_work/cache" XDG_CONFIG_HOME="$BASE/_work/home" PYTHONDONTWRITEBYTECODE=1
export HISTFILE=/dev/null
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME"
umask 077

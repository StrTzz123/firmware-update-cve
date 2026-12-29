export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B05-03" || exit 1
if [ -n "${B05_REPLAY:-}" ]; then
    [[ "$B05_REPLAY" =~ ^run\.[a-zA-Z0-9]{6}$ ]] || exit 1
    cd "out/$B05_REPLAY" || exit 1
    test "$(pwd -P)" = "$HOME/lab_runs/B05-03/out/$B05_REPLAY" || exit 1
fi
umask 077
BASE=$PWD
W=$BASE/_work
O=$BASE/out
PY=$HOME/.conda/envs/iotverify/bin/python
export PYTHONDONTWRITEBYTECODE=1 TMPDIR=$W/tmp XDG_CACHE_HOME=$W/cache XDG_CONFIG_HOME=$W/config XDG_DATA_HOME=$W/data
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME" "$XDG_DATA_HOME"

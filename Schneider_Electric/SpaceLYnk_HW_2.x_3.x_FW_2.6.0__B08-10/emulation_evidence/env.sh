export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B08-10" || exit 1
BASE=$PWD
W=$PWD/_work
OUT=$PWD/out
export BASE W OUT
export TMPDIR=$W/tmp XDG_CACHE_HOME=$W/cache XDG_CONFIG_HOME=$W/conf PYTHONDONTWRITEBYTECODE=1
export LC_ALL=C
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME"
umask 077
if [[ ${B08_REPLAY:-} =~ ^run-[0-9]+-[0-9]+$ ]]; then
    export OUT=$BASE/out/$B08_REPLAY
fi

export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B04-08" || exit 1
BASE=$PWD
OUT=$BASE/out
if [[ ${B04_REPLAY:-} =~ ^replay-[0-9TZ]+-[0-9]+$ ]]; then OUT="$OUT/$B04_REPLAY"; fi
WORK=$BASE/_work
export TMPDIR=$WORK/tmp TEMP=$WORK/tmp TMP=$WORK/tmp PYTHONDONTWRITEBYTECODE=1 XDG_CACHE_HOME=$WORK/cache XDG_CONFIG_HOME=$WORK/config
export PYTHONNOUSERSITE=1
ulimit -c 0
export GOCACHE=$WORK/cache/go GOTMPDIR=$WORK/tmp GOTELEMETRY=off GOENV=off GOPATH=$WORK/go
export IOT_QEMU_MIPSEB=$WORK/qemu-system-mips
export RUNOUT=$OUT

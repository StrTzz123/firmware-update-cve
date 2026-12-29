export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B07-05" || exit 1
export BASE="$PWD" SUPPORT="$PWD/out/support" WORK="$PWD/_work/replay" OUT="${RUN_OUT:-$PWD/out}"
export TMPDIR="$WORK/tmp" XDG_CACHE_HOME="$WORK/cache" XDG_CONFIG_HOME="$WORK/config" PYTHONDONTWRITEBYTECODE=1
export KDIR="$HOME/datasets/kernels/arm_virt" LC_ALL=C
umask 077
ulimit -c 0

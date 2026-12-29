export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B08-24" || exit 1
umask 077
export BASE="$PWD" TMPDIR="$PWD/_work/tmp" PYTHONDONTWRITEBYTECODE=1 XDG_CACHE_HOME="$PWD/_work/cache"
export XDG_CONFIG_HOME="$PWD/_work/config" GOCACHE="$PWD/_work/gocache" GOPATH="$PWD/_work/go" GOMAXPROCS=4
export TMP="$TMPDIR" TEMP="$TMPDIR" HISTFILE=/dev/null

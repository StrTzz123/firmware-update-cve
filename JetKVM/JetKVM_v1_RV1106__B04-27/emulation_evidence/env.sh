set -eu -o pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B04-27"
B=$PWD
W=$B/_work
O=$B/out
P=$HOME/.conda/envs/iotverify/bin/python
export TMPDIR=$W/tmp XDG_CACHE_HOME=$W/cache XDG_CONFIG_HOME=$W/config PYTHONDONTWRITEBYTECODE=1
export HISTFILE=/dev/null

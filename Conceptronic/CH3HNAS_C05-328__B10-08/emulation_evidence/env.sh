export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B10-08" || exit 1
export B=$PWD W=$PWD/_work S=$PWD/out K=$HOME/datasets/kernels/arm_virt
export O="$S"
if [[ ${B10_REPLAY:-} =~ ^replay-[0-9]+-[0-9]+$ ]]; then export O="$S/$B10_REPLAY"; fi
export TMPDIR="$W/tmp" XDG_CACHE_HOME="$W/cache" XDG_CONFIG_HOME="$W/config" XDG_DATA_HOME="$W/data" XDG_STATE_HOME="$W/state" PYTHONDONTWRITEBYTECODE=1
export GOCACHE="$W/go-cache" GOPATH="$W/go" GOMAXPROCS=4 GOFLAGS=-buildvcs=false
export F="$W/unpack/Firmware/CH3HNAS-Funplug.2.4.11.bin"
export PY="$HOME/.conda/envs/iotverify/bin/python"
umask 077
ulimit -c 0

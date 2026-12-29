# Sourced by the stage scripts. B10_LAB = scratch directory for the extraction and the initramfs.
: "${B10_LAB:?set B10_LAB to a scratch directory}"
cd "$B10_LAB" || exit 1
export B=$PWD W=$PWD/_work S=$PWD/out K=${B10_KERNELS:-$HOME/datasets/kernels/arm_virt}
export O="${B10_OUT:-$S}"
export TMPDIR="$W/tmp" XDG_CACHE_HOME="$W/cache" XDG_CONFIG_HOME="$W/config" XDG_DATA_HOME="$W/data" XDG_STATE_HOME="$W/state" PYTHONDONTWRITEBYTECODE=1
export GOCACHE="$W/go-cache" GOPATH="$W/go" GOMAXPROCS=4 GOFLAGS=-buildvcs=false
export F="$W/unpack/Firmware/CH3HNAS-Funplug.2.4.11.bin"
export PY="${B10_PY:-$HOME/.conda/envs/iotverify/bin/python}"
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
umask 077
ulimit -c 0

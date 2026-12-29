#!/usr/bin/env bash
# Reproduce on the server with:
# ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B14-29/out/commands.sh'
# All stages run sequentially. The original run evidence is kept in out/.
set -euo pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B14-29"
export RUN=$PWD W=$PWD/_work PY=$HOME/.conda/envs/iotverify/bin/python
export TMPDIR=$W/tmp XDG_CACHE_HOME=$W/cache XDG_CONFIG_HOME=$W/config XDG_DATA_HOME=$W/data
export GOCACHE=$W/gocache GOTMPDIR=$W/tmp GOPATH=$W/go GOTELEMETRY=off PYTHONDONTWRITEBYTECODE=1
[[ "$(sha256sum sample.fw | cut -d' ' -f1)" == e32eb42fd5afe918e08ad1aea90af4a413b4c4c850223a1312ea8872ed29a209 ]]
mkdir -m 700 "$W" || { echo "Existing _work is left intact" >&2; exit 1; }
export O="$RUN/out/replay-$(date +%Y%m%d-%H%M%S)-$$"
mkdir -m 700 "$O"
echo "Replay output: $O"
cleanup() {
  cd "$RUN"
  if pgrep -a qemu-system | grep -F "$RUN/" >"$O/pgrep.txt"; then
    echo "A B14-29 VM is still active, keeping _work" >&2
    return 1
  fi
  echo "pgrep -a qemu-system | grep -F $RUN/ : no matches" >>"$O/pgrep.txt"
  rm -rf -- "$W"
  sha256sum -c "$O/sample.sha256" >"$O/cleanup.txt"
  test ! -e "$W" && echo '_work removed' >>"$O/cleanup.txt"
}
trap cleanup EXIT
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME"
cp "$RUN"/out/{prepare,layout,probe,evidence,overlay,storage,extend,observe,vm,full,collect}.sh "$RUN"/out/{guest-eth,guest-get,host-get}.py "$RUN"/out/sample.sha256 "$O/"
bash "$O/prepare.sh"
bash "$O/layout.sh"
bash "$O/evidence.sh"
bash "$O/probe.sh"
bash "$O/vm.sh" console 90
bash "$O/overlay.sh" observe
bash "$O/vm.sh" observe 75 -initrd "$W/observe.cpio" -serial "file:$O/guest-observe.log"
bash "$O/overlay.sh" storage
bash "$O/vm.sh" storage 133 -initrd "$W/storage.cpio" -serial "file:$O/guest-storage.log" -chardev null,id=testserial -device pci-serial,chardev=testserial
bash "$O/full.sh"
bash "$O/collect.sh"

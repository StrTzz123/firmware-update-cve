# Common paths for the B10-04 PoC lab.  Source it from the other scripts:
#   cd "$(dirname "$0")" && . ./env.sh
# Everything that is written goes below <report_dir>: scratch in _work/lab (deleted when the report
# is finished), run records in emulation_evidence/glm_run.
EMU="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)"     # <report_dir>/poc/emu
REPORT="$(cd "$EMU/../.." && pwd)"                            # <report_dir>
export PATH="$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH"
PY="$HOME/.conda/envs/iotverify/bin/python"
FWZIP="${FWZIP:-/home/tangzhizhuo/FirmwareUpdateAudit/downloads/batch_10/tenvis/IPC_V2.7.24_HW-V2.4_1129.zip}"
KERN="$HOME/datasets/kernels"
LAB="$REPORT/_work/lab"      # scratch
W="$LAB/b4"                  # extracted firmware + build products
ROOT="$W/rootfs"             # vendor rootfs, never modified
PACK="$W/pack"               # forged packs
O="$LAB/out"                 # logs and run records
mkdir -p "$W/tmp" "$W/cache" "$W/config" "$O"
export TMPDIR="$W/tmp" TMP="$W/tmp" TEMP="$W/tmp"
export XDG_CACHE_HOME="$W/cache" XDG_CONFIG_HOME="$W/config" PYTHONDONTWRITEBYTECODE=1
export LC_ALL=C
export GOPATH="$W/gopath" GOCACHE="$W/cache/go" GOFLAGS="-p=4 -buildvcs=false" GOMAXPROCS=4

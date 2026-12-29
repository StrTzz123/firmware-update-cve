#!/usr/bin/env bash
set -euo pipefail
cd "$HOME/lab_runs/B15-17"
if [[ ${1:-} == --v1 ]]; then
    python out/simplefb_v1.py
    install -m 0755 out/observe_v1.sh _work/stage/lab/observe
else
    python out/add_simplefb.py
    if [[ ${1:-} == --long ]]; then
        install -m 0755 out/observe_long.sh _work/stage/lab/observe
    else
        install -m 0755 out/observe_fb.sh _work/stage/lab/observe
    fi
fi
bash out/pack.sh
python -u out/run_virt.py --fb "$@"

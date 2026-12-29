#!/bin/bash
source out/scripts/env.sh
guard_vm
python -B "$S/run_vm.py"
guard_vm

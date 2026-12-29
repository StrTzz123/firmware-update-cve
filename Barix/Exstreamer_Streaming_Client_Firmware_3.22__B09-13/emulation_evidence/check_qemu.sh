#!/usr/bin/env bash
# Keep unrelated processes on this shared host out of the detailed records.
set -eu
date -u
echo 'pgrep -a qemu-system (other jobs counted only)'
(pgrep -a qemu-system || :) | awk '
/-name B09-13-/ || /lab_runs\/B09-13\// {print; own++; next}
{other++}
END {printf "B09-13=%d other=%d\n", own,other; if(own) exit 1}'

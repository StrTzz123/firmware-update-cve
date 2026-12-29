#!/bin/bash
set -eu
source "$HOME/lab_runs/B13-23/out/env.sh"
dd if=sample.fw of="$W/ubi.bin" bs=1M iflag=skip_bytes,count_bytes skip=3842992 count=24117248 status=none
ubireader_display_info "$W/ubi.bin" >"$OUT/ubi.txt" 2>&1
ubireader_extract_files -o "$W/extracted" "$W/ubi.bin" >"$OUT/extract.log" 2>&1

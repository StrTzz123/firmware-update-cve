#!/usr/bin/env bash
set -eu
cd "$RUN/_work/squashfs"
{
  echo "=== template count, excluding all_type_compare.txt ==="
  grep -il '^hw_module_def=' etc/profiles/* | wc -l
  echo "=== profiles sharing the GPIO module parameter seen in bootinit ==="
  for f in $(grep -il '^hw_module_def=0x81A11105' etc/profiles/*); do
    echo "$f"
    grep -E '^(model_name|cpu|hw_module_def|sensor_model|memory_size|flash_size|isp)=' "$f"
  done
  echo "=== name and layout references, not a runtime trace ==="
  for i in camera_bin/bin/bootinit lib/libbasicutility.so camera_bin/bin/fw_env; do
    echo "$i"
    strings "$i" | grep -E '^(/etc/profiles/%s|profile_name|fw_printenv %s > %s|/dev/mtd0|Load Profile\(%s\):success)$' || :
  done
} > "$RUN/out/profile-info.txt"

#!/usr/bin/env bash
native() {
  dd if=sample.fw of="$W/zImage" bs=1M iflag=skip_bytes,count_bytes skip=1752 count=10378756 status=none
  {
    file "$W/zImage"
    qemu-system-arm --version
    strings "$W/kernel.bin" | grep -E '^Linux version |^BCMRING_[A-Z]+_bootmem|^bcmring_[a-z]+_init' || :
    qemu-system-arm -machine help
  } >"$O/platform.txt"
  local rc=0
  printf 'native_start=%s\n' "$(date -Is)" >> "$O/run.status"
  timeout --kill-after=4s 12s "${iso[@]}" --bind "$W/tmp" /tmp --setenv HOME "$W" -- \
    qemu-system-arm -name B08-08-native -machine virt,highmem=off -cpu cortex-a15 -m 512 -accel tcg \
    -display none -no-reboot -monitor none -serial stdio -nic none -kernel "$W/zImage" \
    -append 'console=ttyAMA0,115200 loglevel=8' < /dev/null >"$O/native.console.log" 2>"$O/native.stderr" || rc=$?
  printf 'native_rc=%s\nnative_end=%s\n' "$rc" "$(date -Is)" >> "$O/run.status"
  pgrep -a qemu-system | grep -F B08-08-native && return 1
  return 0
}

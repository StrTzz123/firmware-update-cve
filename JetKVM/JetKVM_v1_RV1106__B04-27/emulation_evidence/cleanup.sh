# Called by commands.sh only after creating this run's _work.
b0427_capture_qemu() {
  { pgrep -a qemu-system || true; } | awk '/ -name B04-27-|\/lab_runs\/B04-27\// {print;next} {print $1, $2, "[unrelated arguments omitted]"}'
}
b0427_cleanup() {
  local status=$?
  trap - EXIT
  set +e
  cd "$HOME/lab_runs/B04-27" || exit 1
  b0427_capture_qemu >out/qemu.after.txt
  if grep -Eq ' -name B04-27-|/lab_runs/B04-27/' out/qemu.after.txt; then
    echo "A B04-27 QEMU is still running, preserving its working files." >&2
    exit 1
  fi
  if [ "$W" != "$HOME/lab_runs/B04-27/_work" ] || [ -L "$W" ]; then exit 1; fi
  rm -rf -- "$W" || exit 1
  {
    date -Is
    sha256sum -c out/sample.sha256 || exit 1
    test ! -e "$W" || exit 1
    echo "_work absent"
    echo "pgrep -a qemu-system checked. No B04-27 guest remains."
    echo "Other QEMU process count: $(wc -l <out/qemu.after.txt)"
  } >out/cleanup.txt
  cat out/cleanup.txt
  exit "$status"
}

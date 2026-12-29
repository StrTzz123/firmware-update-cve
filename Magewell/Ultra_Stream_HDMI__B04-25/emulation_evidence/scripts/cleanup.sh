#!/bin/bash
# The caller owns the B04-25 scratch tree. Never signal unrelated VMs.
source out/scripts/env.sh
{
  date -Is
  echo 'pgrep -a qemu-system, displaying PID and program name for unrelated tasks only'
  rc=0
  vms=$(pgrep -a qemu-system) || rc=$?
  if (( rc > 1 )); then echo "pgrep failed, exit=$rc"; exit 1; fi
  if [[ -n "$vms" ]]; then printf '%s\n' "$vms" | cut -d' ' -f1,2; else echo 'none'; fi
  if [[ "$vms" == *"$B/_work/"* ]]; then
     echo "A QEMU still uses B04-25, keeping scratch"
     exit 1
  fi
  echo 'B04-25 QEMU count: 0'
  [[ "$PWD" == "$HOME/lab_runs/B04-25" && "$W" == "$PWD/_work/v" && ! -L "$B/_work" ]]
  rm -rf -- "$B/_work"
  [[ ! -e "$B/_work" && ! -L "$B/_work" ]]
  echo '_work removed'
  echo '65d0c60f946288371cc0ee5bb628838c77ed90296809c18ea0c3f0d2ff54ac93  sample.fw' | sha256sum -c -
  sha256sum sample.fw
  date -Is
} > "$O/cleanup.txt" 2>&1
cat "$O/cleanup.txt"

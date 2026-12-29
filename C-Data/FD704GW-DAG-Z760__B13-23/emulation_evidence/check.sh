#!/bin/bash
set -eu
source "$HOME/lab_runs/B13-23/out/env.sh"
date -Is
sha256sum -c "$LAB/out/sample.sha256"
echo 'pgrep -a qemu-system  (only B13-23 command lines retained)'
result="$(pgrep -a qemu-system || test $? = 1)"
if [[ -n "$result" ]]; then
  printf '%s\n' "$result" | awk -v path="$LAB/" 'index($0,path){print;own++} END {print "matching B13-23:",own+0;print "unrelated:",NR-own;exit(own!=0)}'
else
  echo 'matching B13-23: 0'
  echo 'unrelated: 0'
fi
if [[ -e "$W" || -L "$W" ]]; then echo '_work present'; else echo '_work absent'; fi

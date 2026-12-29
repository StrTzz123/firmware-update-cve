#!/usr/bin/env bash
# Called on Tsinghua from a private per-run directory containing out/ and _work/.
set -eu
stage=$1
case "$stage" in
  pass1) board=''; limit=105; end=75 ;;
  pass2) board=out/board-init; limit=70; end=35 ;;
  pass3) board=out/board-late; limit=260; end=170 ;;
  pass4) board=out/board-env; limit=280; end=175 ;;
  pass5|wired) board=out/board-wired; limit=400; end=360 ;;
  *) exit 2 ;;
esac
test ! -e "out/$stage"
bash out/launch.sh "$stage" "$limit" "$board" &
runner=$!
stop_run(){
  touch _work/stop
  wait "$runner" || :
}
trap stop_run EXIT
trap 'exit 1' HUP INT TERM
d=out/$stage
probed=0
ready=0
for ((i=1;i<=end;i++)); do
  sleep 1
  kill -0 "$runner" 2>/dev/null || break
  [[ -f "$d/guest.log" ]] || continue
  if ((probed==0)) && grep -qE ':80 +.*LISTEN +[0-9]+/lighttpd' "$d/guest.log"; then
    bash out/http.sh "$d" early-
    probed=1
  fi
  if grep -Fq '[lab] boot_progress=10' "$d/guest.log"; then
    ((ready+=1))
    if (( ready>=10 )); then break; fi
  fi
done
if [[ -r _work/vm.pid ]]; then
  bash out/http.sh "$d"
  bash out/check-ui.sh "$d"
  sleep 4
  bash out/http.sh "$d" repeat-
fi
stop_run
trap - EXIT HUP INT TERM
cat "$d/run.log"

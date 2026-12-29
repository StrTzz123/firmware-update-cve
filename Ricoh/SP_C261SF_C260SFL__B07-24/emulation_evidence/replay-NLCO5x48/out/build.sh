#!/bin/bash
set -eu
gcc -O2 -Wall -fPIC -shared -I/usr/include/glib-2.0 -I/usr/lib/x86_64-linux-gnu/glib-2.0/include "$1" -o _work/board.so -lglib-2.0

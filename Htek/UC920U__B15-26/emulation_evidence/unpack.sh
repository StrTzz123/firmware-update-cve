#!/usr/bin/env bash
set -eu
7z x -o_work sample.fw >out/unpack.log
binwalk _work/920U/fw920U.rom >out/binwalk.txt 2>&1

#!/bin/bash
set -euo pipefail
cd "$HOME/lab_runs/B13-02"
B=$PWD
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
export TMPDIR="$B/_work/tmp" HOME="$B/_work" GOCACHE="$B/_work/cache/go" GOPATH="$B/_work/go" GOENV=off GOTELEMETRY=off CGO_ENABLED=0 GOOS=linux GOARCH=arm GOARM=7
go build -p 6 -trimpath -ldflags='-s -w' -o _work/serial out/serial.go

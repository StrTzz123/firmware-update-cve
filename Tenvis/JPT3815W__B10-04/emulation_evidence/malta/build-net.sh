#!/bin/bash
set -eu
source "$HOME/lab_runs/B10-04/out/malta/env.sh"
GOTELEMETRY=off GOENV=off GOOS=linux GOARCH=mipsle GOMIPS=softfloat CGO_ENABLED=0 go build -trimpath -ldflags='-s -w' -o "$W/netinit" "$O/netinit.go"
file "$W/netinit"

#!/bin/bash
set -euo pipefail
host=${1:?verified Pi SSH alias}
args=()
for port in 8096 8080 9696 7878 8989 8686 8789; do
  local_port=$((port+10000))
  if [[ $port == 8080 ]]; then local_port=8080; fi
  args+=(-L "127.0.0.1:$local_port:127.0.0.1:$port")
done
echo 'Keep this terminal open. Use the setup links in README.md.'
exec ssh -o StrictHostKeyChecking=yes -o ExitOnForwardFailure=yes -N "${args[@]}" "$host"

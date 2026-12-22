#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
shopt -s nullglob
rtl=(fpga/*.v fpga/*.sv)
benches=(fpga/tb/tb_*.sv)
if (( ${#rtl[@]} == 0 || ${#benches[@]} == 0 )); then
  echo "No RTL or testbenches found" >&2
  exit 1
fi
work="$(mktemp -d)"
trap 'rm -rf -- "$work"' EXIT
for tb in "${benches[@]}"; do
  top="$(basename -- "$tb" .sv)"
  if [[ $# -gt 0 && "$1" != "$top" ]]; then continue; fi
  echo "=== $top ==="
  iverilog -g2012 -Wall -s "$top" -o "$work/test.vvp" "${rtl[@]}" "$tb"
  timeout 240s vvp "$work/test.vvp" >"$work/$top.log" 2>&1 || {
    rc=$?
    grep . "$work/$top.log" || true
    echo "$top: vvp did not complete successfully (exit $rc)" >&2
    exit "$rc"
  }
  grep . "$work/$top.log"
  grep -qE "^[[:space:]]*(${top}[[:space:]]+)?PASS\\b" "$work/$top.log"
  if grep -qE '^\s*(FATAL:|FAIL\b|ERROR:)' "$work/$top.log"; then exit 1; fi
  ran=1
done
if [[ ${ran:-0} != 1 ]]; then echo "Unknown bench: $1" >&2; exit 1; fi

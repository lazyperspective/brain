#!/bin/bash
# usage: anim.sh <framedir> <ss>   -- renders 60 drawings with 2 niced workers
D=$1; SS=${2:-2}
cd "$(dirname "$0")"
nice -n 10 python3 render.py anim 0 2 "$D" "$SS" > "$D.w0.log" 2>&1 &
nice -n 10 python3 render.py anim 1 2 "$D" "$SS" > "$D.w1.log" 2>&1 &
wait

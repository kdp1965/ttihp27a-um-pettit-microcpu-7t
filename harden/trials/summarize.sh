#!/bin/sh
# summarize.sh TAG...  : one block of the deciding numbers per run (from harden/)
#   exit code, the global router's Metal2 / Metal3 use, the post-CTS cell area and
#   utilization, any legalization failure, the detailed router's trail, metrics.py
for t in "$@"; do
  echo "===== $t ====="
  grep -h "^$t exit" ../harden-*.done 2>/dev/null
  echo "GRT: $(grep -h 'Metal[23]  *[0-9]* *[0-9]* *[0-9.]*%' ../harden-$t.log | head -2 | awk '{printf "%s %s  ", $1, $4}')"
  grep -h 'design__instance__area__stdcell\|design__instance__utilization"' runs/$t/*resizertimingpostcts*/or_metrics_out.json 2>/dev/null | head -2 | tr -d '\t'
  grep -B1 -A3 "check failed" ../harden-$t.log | head -8
  echo "DRT: $(grep -h 'Number of violations' ../harden-$t.log | sed 's/.*= //; s/\. *//' | tr '\n' ' ')"
  python3 metrics.py runs/$t 2>/dev/null | grep -E "stdcell|util|clock buf|wire|hold ws|setup ws|route DRC|magic|LVS|antenna|slew"
done

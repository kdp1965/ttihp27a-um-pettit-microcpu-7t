#!/bin/sh
# progress.sh TAG... : one line per running harden (from harden/): synthesized area, GRT layer use, post-CTS area, the router's trail so far
for t in "$@"; do
  synth=$(grep -h 'Chip area for module' ../harden-$t.log 2>/dev/null | tail -1 | sed 's/.*: //; s/ *$//')
  grt=$(grep -h 'Metal[23]  *[0-9]* *[0-9]* *[0-9.]*%' ../harden-$t.log 2>/dev/null | awk '{printf "%s %s ", $1, $4}')
  cts=$(grep -h 'design__instance__area__stdcell"' runs/$t/*resizertimingpostcts*/or_metrics_out.json 2>/dev/null | sed 's/.*: //; s/,//')
  drt=$(grep -h 'Number of violations' ../harden-$t.log 2>/dev/null | sed 's/.*= //; s/\. *//' | tr '\n' ' ')
  echo "$t: synth $synth | GRT $grt| post-CTS $cts | DRT $drt"
done

#!/bin/sh
# The margin-stripe tile (trials/trial_margin.json) under three designs, at once:
#   m6  = the r6 design (eight clocks, INCP/DECP, flags)        microcpu harden
#   mc1 = the MicroCPU as designed (four clocks, ARST, AREA 1)  microcpu harden, trial_margin_orig.json
#   ma1 = the 16-bit ADPCM codec (async variant)                adpcm harden, trial_margin16.json
# The two microcpu runs are staggered: configure.py shares config_merged.json.
MC=$HOME/projects/tiny_tapeout/ttihp27a/ttihp27a-um-pettit-microcpu/harden
MA=$HOME/projects/tiny_tapeout/ttihp27a/ttihp27a-um-pettit-adpcm/harden
DONE=$MC/../harden-margin.done
(cd $MC && make hardenpy TAG=m6 OVERLAY=trials/trial_margin.json > ../harden-m6.log 2>&1; echo "m6 exit $?" >> $DONE) &
(cd $MA && make hardenpy TAG=ma1 OVERLAY=trials/trial_margin16.json > ../harden-ma1.log 2>&1; echo "ma1 exit $?" >> $DONE) &
sleep 45
(cd $MC && make hardenpy TAG=mc1 OVERLAY=trials/trial_margin_orig.json > ../harden-mc1.log 2>&1; echo "mc1 exit $?" >> $DONE) &
wait

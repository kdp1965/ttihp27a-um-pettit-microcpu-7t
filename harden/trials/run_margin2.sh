#!/bin/sh
# Two more draws of the MicroCPU as designed on the margin-stripe tile (mc1 at density 96 froze
# at 18 Metal2 shorts): mc2 at density 94, mc3 at 92.  Staggered: configure.py shares config_merged.json.
MC=$HOME/projects/tiny_tapeout/ttihp27a/ttihp27a-um-pettit-microcpu/harden
DONE=$MC/../harden-margin.done
(cd $MC && make hardenpy TAG=mc2 OVERLAY=trials/trial_margin_orig_mc2.json > ../harden-mc2.log 2>&1; echo "mc2 exit $?" >> $DONE) &
sleep 45
(cd $MC && make hardenpy TAG=mc3 OVERLAY=trials/trial_margin_orig_mc3.json > ../harden-mc3.log 2>&1; echo "mc3 exit $?" >> $DONE) &
wait

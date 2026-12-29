#!/bin/sh
# r6 = the design (INCP / DECP + the flags view); r6f = the flags view alone; r6p = INCP / DECP alone.  Staggered: configure.py shares config_merged.json.
cd "$(dirname "$0")/harden" || exit 1
(make harden TAG=r6 > ../harden-r6.log 2>&1; echo "r6 exit $?" >> ../harden-r6.done) &
sleep 45
(make harden TAG=r6f OVERLAY=trials/trial_r6f.json > ../harden-r6f.log 2>&1; echo "r6f exit $?" >> ../harden-r6.done) &
sleep 45
(make harden TAG=r6p OVERLAY=trials/trial_r6p.json > ../harden-r6p.log 2>&1; echo "r6p exit $?" >> ../harden-r6.done) &
wait

#!/bin/bash
# Compute-node step: evidence packets for the Prosecutor + Judge review (no API calls here).
# Packets cover every run of the given lists that finished and has automatic check results;
# crashed runs (no checks.json) are rejected by code and covered by the Engineer packets.
#   sbatch -p main -c 2 --mem=8G -t 00:30:00 -o logs/packets_screen.txt sims/slurm/build_review_packets.sh screen runs/S_grid.txt runs/S_repl.txt runs/S_repl_c06.txt
#   sbatch ... sims/slurm/build_review_packets.sh finalists runs/S_fin.txt
set -euo pipefail
export OPENBLAS_NUM_THREADS=1
NAME=${1:?packet set name}; shift
RUNS=$(for l in "$@"; do for d in $(cat $l); do if [ -f $d/checks.json ]; then echo $d; fi; done; done)
echo "$(echo $RUNS | wc -w) runs with checks"
mkdir -p data/packets
.venv/bin/python -m agents.review $RUNS --packets-out data/packets/$NAME.json
git add -f data/packets/$NAME.json
git commit -qm "Review packets: $NAME ($(echo $RUNS | wc -w) checked runs)" && git pull -q --rebase && git push -q
echo PACKETS_DONE

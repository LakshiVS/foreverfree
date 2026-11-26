#!/bin/bash
# Compute-node build step (Nov 26): the three finalists' confirmatory water seeds 4 and 5
# (PROTOCOL 7) and their corrected-hexadecane oil follow-up runs, seeds 1-3 (PROTOCOL 4b item 6, 0.4.1 item 2).
# Finalists are read from results/finalists.json, written after every replacement had finished.
#   sbatch -p main -c 2 --mem=16G -t 01:00:00 -o logs/build_finalists.txt sims/slurm/build_finalists.sh
set -euo pipefail
export OPENBLAS_NUM_THREADS=1
PY=.venv/bin/python
FIN=$($PY -c "import json; print(' '.join(json.load(open('results/finalists.json'))['finalists']))")
echo "finalists: $FIN"
$PY -m sims.screen build $FIN --seeds 4 5 --list runs/S_fin.txt
$PY -m sims.oil_followup build $FIN --list runs/O_fin.txt
git add -f data/runs.csv runs/S_fin.txt runs/O_fin.txt
git commit -qm "Built finalist seeds 4-5 and their oil follow-up runs ($FIN)" && git pull -q --rebase && git push -q
echo BUILD_DONE

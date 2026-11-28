#!/bin/bash
# Compute-node step (PROTOCOL 0.4.4 rule applied to the 0.4.3 grid): once the 16 grid oil runs end,
# collect them, build 2 ns extensions of the completed ones only, and submit those.
#   sbatch -p main -c 2 --mem=16G -t 01:00:00 --dependency=afterany:14984962 -o logs/extend_oil_grid.txt sims/slurm/extend_oil_grid.sh
set -euo pipefail
export OPENBLAS_NUM_THREADS=1
git checkout data/jobs.csv 2>/dev/null || true
git pull -q
.venv/bin/python -m tools.slurm collect runs/O_grid.txt || true
.venv/bin/python -m sims.oil_followup extend --list runs/O_grid_ext.txt --only runs/O_grid.txt
.venv/bin/python -m tools.slurm submit runs/O_grid_ext.txt --time 08:00:00
git add -f data/runs.csv data/jobs.csv runs/O_grid_ext.txt runs/O_alk_*_s1/ext/extension.json
git commit -qm "PROTOCOL 0.4.4 rule on the 0.4.3 grid: built and submitted 2 ns extensions" && git pull -q --rebase && git push -q
echo OIL_GRID_EXT_SUBMITTED

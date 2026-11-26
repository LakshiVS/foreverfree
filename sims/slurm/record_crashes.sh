#!/bin/bash
# Compute-node step (Nov 26): re-collect the screening lists so the runs that crashed before
# LAMMPS finished are recorded as rejected with Slurm's reason (tools.slurm collect + crash.json).
# Oil lists are collected later, with the oil table.
#   sbatch -p main -c 2 --mem=8G -t 00:30:00 -o logs/record_crashes.txt sims/slurm/record_crashes.sh
set -euo pipefail
export OPENBLAS_NUM_THREADS=1
PY=.venv/bin/python
for l in runs/S_grid.txt runs/S_repl.txt runs/S_repl_c06.txt; do $PY -m tools.slurm collect $l | grep -v ' passed '; done
git add -f data/runs.csv runs/S_*/crash.json
git commit -qm "Record the 8 crashed screening runs as rejected, with Slurm's reason" && git pull -q --rebase && git push -q
echo RECORD_DONE

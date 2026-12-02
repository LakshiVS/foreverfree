#!/bin/bash
# Parallel analysis speed-up: contact angles of 38 screening runs re-measured on 1-16 CPU processes.
#   sbatch -p main -c 16 --mem=64G -t 02:00:00 -o logs/parallel_analysis.txt sims/slurm/parallel_analysis.sh
set -euo pipefail
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
.venv/bin/python -m tools.parallel_analysis runs/S_alk_*_s1 runs/S_alk_*_s2 --procs 1 2 4 8 16
git add -f results/analysis_speedup.json
git commit -qm "Parallel analysis speed-up: contact angles on 1-16 processes" && git pull -q --rebase && git push -q
echo PARALLEL_ANALYSIS_DONE

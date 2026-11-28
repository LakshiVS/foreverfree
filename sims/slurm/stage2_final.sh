#!/bin/bash
# Compute-node step after the stage-2 replacements (PROTOCOL 0.4.5) end, then the 0.4.7 plane check.
#   sbatch --dependency=afterany:<repl job> -p main -c 16 --mem=48G -t 03:00:00 -o logs/stage2_final.txt sims/slurm/stage2_final.sh
set -euo pipefail
export OPENBLAS_NUM_THREADS=1
PY=.venv/bin/python
git checkout data/jobs.csv 2>/dev/null || true
git pull -q --ff-only
$PY -m tools.slurm collect runs/stage2_repl.txt
$PY -m sims.screen table
$PY -m sims.analysis confirm2
git add -f data/runs.csv results/screen_table.json results/confirmatory_stage2.json
git commit -qm "Stage 2 final (PROTOCOL 0.4.5): replacements collected, confirm2" && git pull -q --rebase && git push -q
$PY -m tools.plane_check --workers 16
git add -f results/plane_check.json
git commit -qm "Plane check (PROTOCOL 0.4.7, exploratory)" && git pull -q --rebase && git push -q
echo STAGE2_FINAL_DONE

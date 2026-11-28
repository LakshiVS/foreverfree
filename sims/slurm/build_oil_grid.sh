#!/bin/bash
# Compute-node build (PROTOCOL 0.4.3, judged by the 0.4.4 rule): one corrected-oil droplet on each of
# the 16 remaining grid candidates. Runs are 3 + 2 ns now; the 2 ns extension follows when they finish.
#   sbatch -p main -c 2 --mem=16G -t 01:30:00 -o logs/build_oil_grid.txt sims/slurm/build_oil_grid.sh
set -euo pipefail
export OPENBLAS_NUM_THREADS=1
C="alk_c06_d35 alk_c06_d46 alk_c08_d25 alk_c08_d35 alk_c08_d46 alk_c10_d25 alk_c10_d35 alk_c10_d46 alk_c12_d25 alk_c14_d46 alk_c16_d25 alk_c16_d35 alk_c16_d46 alk_c18_d25 alk_c18_d35 alk_c18_d46"
.venv/bin/python -m sims.oil_followup build $C --seeds 1 --list runs/O_grid.txt
.venv/bin/python -m tools.slurm submit runs/O_grid.txt --time 18:00:00
git add -f data/runs.csv data/jobs.csv runs/O_grid.txt
git commit -qm "PROTOCOL 0.4.3: built and submitted one oil droplet on each of the 16 remaining grid candidates" && git pull -q --rebase && git push -q
echo OIL_GRID_SUBMITTED

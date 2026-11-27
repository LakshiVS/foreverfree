#!/bin/bash
# Compute-node step (Nov 26): the corrected-oil follow-up table (PROTOCOL 4b item 6, 0.4.1 item 2)
# and the website trajectories (tools/site_export.py carc), both read from dump files that live here.
#   sbatch -p main -c 4 --mem=32G -t 02:00:00 -o logs/oil_site.txt sims/slurm/oil_table_and_site.sh
set -euo pipefail
export OPENBLAS_NUM_THREADS=1
PY=.venv/bin/python
$PY -m sims.oil_followup table
git add -f results/oil_followup.json
git commit -qm "Corrected-oil follow-up table: CH3, F8H2 and the three finalists" || true
$PY -m tools.site_export carc
git add -f docs/assets/data
git commit -qm "Website trajectories: one passed run per coating (water) and the corrected oil runs" || true
git pull -q --rebase && git push -q
echo OIL_SITE_DONE

#!/bin/bash
# Compute-node build (PROTOCOL 0.4.5): water seeds 6-12 for the three finalists and both references.
#   sbatch -p main -c 2 --mem=16G -t 01:30:00 -o logs/build_stage2.txt sims/slurm/build_stage2.sh
set -euo pipefail
export OPENBLAS_NUM_THREADS=1
PY=.venv/bin/python
FIN=$($PY -c "import json; print(' '.join(json.load(open('results/finalists.json'))['finalists']))")
$PY -m sims.screen build $FIN --seeds 6 7 8 9 10 11 12 --list runs/S_stage2_fin.txt
cp runs/B_list.txt runs/B_list_prev.txt 2>/dev/null || true
$PY -m sims.stage_a build --prefix B --only ch3 f8h --seeds 6 7 8 9 10 11 12
mv runs/B_list.txt runs/B_stage2_refs.txt
[ -f runs/B_list_prev.txt ] && mv runs/B_list_prev.txt runs/B_list.txt
$PY -c "from tools.registry import ingest; from pathlib import Path; ingest([Path(l.strip()) for l in open('runs/B_stage2_refs.txt') if l.strip()])"
cat runs/S_stage2_fin.txt runs/B_stage2_refs.txt > runs/stage2.txt
git add -f data/runs.csv runs/S_stage2_fin.txt runs/B_stage2_refs.txt runs/stage2.txt
git commit -qm "Built PROTOCOL 0.4.5 stage-2 runs: finalist and reference water seeds 6-12" && git pull -q --rebase && git push -q
echo STAGE2_BUILT

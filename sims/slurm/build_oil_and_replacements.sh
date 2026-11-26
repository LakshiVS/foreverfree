#!/bin/bash
# Compute-node build step (Nov 25): 9 replacement seeds (PROTOCOL 0.4.1 item 1), the oil follow-up
# reference runs (item 2), and the crash-log tails of the four runs that died without an error line.
#   sbatch -p main -c 2 --mem=16G -t 01:00:00 -o logs/build_oil_repl.txt sims/slurm/build_oil_and_replacements.sh
set -euo pipefail
export OPENBLAS_NUM_THREADS=1
PY=.venv/bin/python
$PY -m sims.screen replace runs/S_alk_c06_d35_s1 runs/S_alk_c08_d25_s1 runs/S_alk_c10_d46_s2 \
    runs/S_alk_c14_d25_s3 runs/S_alk_c14_d46_s2 runs/S_alk_c16_d46_s2 runs/S_alk_c18_d35_s2 \
    runs/S_alk_c18_d46_s3 runs/S_alk_c16_d25_s1 --list runs/S_repl.txt
$PY -m sims.oil_followup build ch3 f8h --list runs/O_refs.txt
for r in S_alk_c06_d25_s1 S_alk_c06_d25_s2 S_alk_c06_d25_s3 S_alk_c16_d25_s1; do
  n=$(grep -n "^runs/$r$" runs/S_grid.txt | cut -d: -f1)
  echo "===== $r  gpu: $(cat runs/$r/gpu.txt 2>/dev/null)  task $((n - 1))"
  echo "--- log.lammps (last 30)"; tail -n 30 runs/$r/log.lammps || true
  echo "--- stdout.txt (last 15)"; tail -n 15 runs/$r/stdout.txt || true
  echo "--- slurm (last 15)"; tail -n 15 logs/slurm/ff-aa_14834250_$((n - 1)).out || true
  echo "--- sacct"; sacct -j 14834250_$((n - 1)) -n -o JobID%20,State,ExitCode,Elapsed,NodeList%20,MaxRSS || true
done > logs/crash_tails.txt 2>&1
git add -f data/runs.csv logs/crash_tails.txt runs/S_repl.txt runs/O_refs.txt
git commit -qm "Built 9 replacement seeds and 6 corrected-oil reference runs; crash-log tails for triage" && git pull -q --rebase && git push -q
echo BUILD_DONE

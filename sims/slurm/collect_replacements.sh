#!/bin/bash
# Compute-node collection step (Nov 26): automatic checks on the 12 replacement seeds
# (PROTOCOL 0.4.1 item 1), the screen table, and the finalist choice, which the protocol allows
# only now that every replacement has finished. Also saves the crash-log tails of the replacements
# that died, for the record (a replacement is never replaced).
#   sbatch -p main -c 4 --mem=16G -t 01:00:00 -o logs/collect_repl.txt sims/slurm/collect_replacements.sh
set -euo pipefail
export OPENBLAS_NUM_THREADS=1
PY=.venv/bin/python
$PY -m tools.slurm collect runs/S_repl.txt
$PY -m tools.slurm collect runs/S_repl_c06.txt
for pair in "S_repl.txt 14873286" "S_repl_c06.txt 14874587"; do
  set -- $pair
  i=0
  for d in $(cat runs/$1); do
    r=$(basename $d)
    if ! grep -q FOREVERFREE_RUN_COMPLETE $d/log.lammps 2>/dev/null; then
      echo "===== $r  gpu: $(cat $d/gpu.txt 2>/dev/null)  job $2_$i"
      echo "--- log.lammps (last 20)"; tail -n 20 $d/log.lammps || true
      echo "--- stdout.txt (last 10)"; tail -n 10 $d/stdout.txt || true
      echo "--- slurm (last 10)"; tail -n 10 logs/slurm/ff-aa_$2_$i.out || true
      echo "--- sacct"; sacct -j $2_$i -n -o JobID%20,State,ExitCode,Elapsed,NodeList%20,MaxRSS || true
    fi
    i=$((i + 1))
  done
done > logs/crash_tails_replacements.txt 2>&1
$PY -m sims.screen table
$PY -m sims.analysis finalists
git add -f data/runs.csv logs/crash_tails_replacements.txt results/screen_table.json results/finalists.json
git commit -qm "Collected the 12 replacement seeds; screen table and finalists (PROTOCOL 0.4.1 item 1)" && git pull -q --rebase && git push -q
echo COLLECT_DONE

#!/bin/bash
# Physics gate (V1 + speed): CH3- vs fluorinated monolayer, one droplet per array task.
# Submit from the repo root on CARC:   sbatch sims/slurm/gate_array.slurm
# Checked on Discovery 2026-11-18: gpu partition has a100, a40, l40s, v100, p100
# nodes (2-day limit); QOS 'normal' allows 36 GPUs per user.
#SBATCH --job-name=ff-gate
#SBATCH --account=anakano_429
#SBATCH --partition=gpu
#SBATCH --gres=gpu:a40:1                # a40 has the most free-ish nodes; a100 also fine
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --time=06:00:00
#SBATCH --array=0-2
#SBATCH --output=logs/slurm/%x_%A_%a.out

set -euo pipefail
module purge
module load gcc/13.3.0 lammps-gpu/20240829   # provides lmp_gpu; libcuda only exists on GPU nodes

RUNS=(gate_ch3 gate_cf3 gate_f8h)
RUN=${RUNS[$SLURM_ARRAY_TASK_ID]}
cd "runs/$RUN"

nvidia-smi --query-gpu=name,memory.total --format=csv > gpu.txt
start=$(date +%s)
# GPU package: pair, PPPM and neighbour lists on the GPU, 1 MPI rank.
# Benchmarked on a P100 (20,856 atoms): 1 rank + CPU neighbour lists 2.1-2.8 ns/day;
# 1 rank + GPU neighbour lists 12.5 ns/day; 8 ranks sharing the GPU blew up in
# minimisation (CUDA error 700), so stay at 1 rank.
srun lmp_gpu -sf gpu -pk gpu 1 -in in.lammps -log log.lammps > stdout.txt 2>&1
end=$(date +%s)

python3 - <<EOF
import json
secs = $end - $start
json.dump({"wall_seconds": secs, "gpu_hours": secs / 3600.0, "gpus": 1,
           "slurm_job_id": "${SLURM_ARRAY_JOB_ID}_${SLURM_ARRAY_TASK_ID}"},
          open("timing.json", "w"), indent=2)
EOF
grep -q FOREVERFREE_RUN_COMPLETE log.lammps

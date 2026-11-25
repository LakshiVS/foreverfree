#!/bin/bash
# One parallel benchmark case. Resources are given on the sbatch line by sims/scaling.py:
#   GPU: sbatch --gres=gpu:<type>:N --ntasks=N  scale.slurm <case_dir> gpu N
#   CPU: sbatch --ntasks=N --gres=gpu:<type>:1  scale.slurm <case_dir> cpu N   (CPU styles only)
#SBATCH --job-name=ff-scale
#SBATCH --account=anakano_429
#SBATCH --partition=gpu
#SBATCH --cpus-per-task=1
#SBATCH --mem=32G
#SBATCH --time=02:00:00
#SBATCH --output=logs/slurm/%x_%j.out

set -euo pipefail
CASE=${1:?case dir}; MODE=${2:?gpu|cpu}; N=${3:?ranks}
module purge
module load gcc/13.3.0 lammps-gpu/20240829
cd "$CASE"
nvidia-smi --query-gpu=name --format=csv,noheader | head -1 > gpu.txt || true
lscpu | grep "Model name" > cpu.txt || true
if [ "$MODE" = gpu ]; then
  srun -n "$N" lmp_gpu -sf gpu -pk gpu "$N" -in in.lammps -log log.lammps > stdout.txt 2>&1
else
  srun -n "$N" lmp_gpu -in in.lammps -log log.lammps > stdout.txt 2>&1
fi
echo "{\"mode\": \"$MODE\", \"ranks\": $N, \"slurm_job_id\": \"$SLURM_JOB_ID\", \"node\": \"$(hostname)\"}" > case.json
grep -q FOREVERFREE_RUN_COMPLETE log.lammps

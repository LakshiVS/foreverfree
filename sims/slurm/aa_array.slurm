#!/bin/bash
# All-atom droplets as one job array; line N of the list file is task N.
#   sbatch --array=0-20 sims/slurm/aa_array.slurm runs/stageA_list.txt
# GPU package, 1 MPI rank, GPU neighbour lists (12-13 ns/day on P100/A40, ~3 h per run).
#SBATCH --job-name=ff-aa
#SBATCH --account=anakano_429
#SBATCH --partition=gpu
#SBATCH --gres=gpu:1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --time=05:00:00
#SBATCH --output=logs/slurm/%x_%A_%a.out

set -euo pipefail
LIST=${1:?usage: sbatch --array=0-N aa_array.slurm runs/<list>.txt}
RUN_DIR=$(sed -n "$((SLURM_ARRAY_TASK_ID + 1))p" "$LIST")
module purge
module load gcc/13.3.0 lammps-gpu/20240829
cd "$RUN_DIR"
nvidia-smi --query-gpu=name --format=csv,noheader > gpu.txt
start=$(date +%s)
srun lmp_gpu -sf gpu -pk gpu 1 -in in.lammps -log log.lammps > stdout.txt 2>&1
end=$(date +%s)
echo "{\"wall_seconds\": $((end - start)), \"gpu_hours\": $(awk "BEGIN{print ($end-$start)/3600}"), \"gpu\": \"$(cat gpu.txt)\", \"slurm_job_id\": \"${SLURM_ARRAY_JOB_ID}_${SLURM_ARRAY_TASK_ID}\"}" > timing.json
grep -q FOREVERFREE_RUN_COMPLETE log.lammps

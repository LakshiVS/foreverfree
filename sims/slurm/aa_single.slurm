#!/bin/bash
# One all-atom run on one GPU (GPU package, 1 MPI rank).
#   sbatch sims/slurm/aa_single.slurm runs/<name>
#SBATCH --job-name=ff-aa1
#SBATCH --account=anakano_429
#SBATCH --partition=gpu
#SBATCH --gres=gpu:1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --time=05:00:00
#SBATCH --output=logs/slurm/%x_%j.out

set -euo pipefail
RUN_DIR=${1:?usage: sbatch aa_single.slurm runs/<name>}
module purge
module load gcc/13.3.0 lammps-gpu/20240829
cd "$RUN_DIR"
nvidia-smi --query-gpu=name --format=csv,noheader > gpu.txt
start=$(date +%s)
srun lmp_gpu -sf gpu -pk gpu 1 -in in.lammps -log log.lammps > stdout.txt 2>&1
end=$(date +%s)
echo "{\"wall_seconds\": $((end - start)), \"gpu_hours\": $(awk "BEGIN{print ($end-$start)/3600}"), \"gpu\": \"$(cat gpu.txt)\", \"slurm_job_id\": \"$SLURM_JOB_ID\"}" > timing.json
grep -q FOREVERFREE_RUN_COMPLETE log.lammps

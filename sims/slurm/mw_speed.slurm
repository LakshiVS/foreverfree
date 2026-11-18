#!/bin/bash
# Gate speed check: one full mW screening droplet (0.5 ns + 1 ns) on one GPU,
# timed end to end, then its contact angle measured.
#   python -m tools.screening runs/mw_ch3 --like gate_ch3
#   sbatch sims/slurm/mw_speed.slurm runs/mw_ch3
#SBATCH --job-name=ff-mw-speed
#SBATCH --account=anakano_429
#SBATCH --partition=gpu
#SBATCH --gres=gpu:1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=8G
#SBATCH --time=01:30:00
#SBATCH --output=logs/slurm/%x_%j.out

set -euo pipefail
RUN_DIR=${1:?usage: sbatch mw_speed.slurm runs/<name>}
module purge
module load gcc/13.3.0 lammps-gpu/20240829
cd "$RUN_DIR"
nvidia-smi --query-gpu=name --format=csv,noheader > gpu.txt
start=$(date +%s)
# pair hybrid needs CPU neighbour lists on the GPU package (neigh no)
srun lmp_gpu -sf gpu -pk gpu 1 neigh no -in in.lammps -log log.lammps > stdout.txt 2>&1
end=$(date +%s)
echo "{\"wall_seconds\": $((end - start)), \"gpu_hours\": $(awk "BEGIN{print ($end-$start)/3600}"), \"gpu\": \"$(cat gpu.txt)\", \"slurm_job_id\": \"$SLURM_JOB_ID\"}" > timing.json
cat timing.json
grep -E "Performance|FOREVERFREE_RUN_COMPLETE" log.lammps

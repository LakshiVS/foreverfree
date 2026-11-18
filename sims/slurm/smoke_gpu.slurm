#!/bin/bash
# A9 smoke test on a real GPU (debug partition, 1 h limit): confirms the CARC
# lammps-gpu build has every style we use, and times 1,000 steps so we can
# predict the cost of a full droplet before spending GPU-hours on it.
#   python -m tools.lammps_io runs/gate_ch3 --protocol smoke   (writes in.lammps)
#   sbatch sims/slurm/smoke_gpu.slurm runs/gate_ch3
#SBATCH --job-name=ff-smoke
#SBATCH --account=anakano_429
#SBATCH --partition=debug
#SBATCH --gres=gpu:a40:1
#SBATCH --ntasks=8
#SBATCH --cpus-per-task=1
#SBATCH --mem=16G
#SBATCH --time=00:20:00
#SBATCH --output=logs/slurm/%x_%j.out

set -euo pipefail
RUN_DIR=${1:?usage: sbatch smoke_gpu.slurm runs/<name>}
module purge
module load gcc/13.3.0 lammps-gpu/20240829
cd "$RUN_DIR"
nvidia-smi --query-gpu=name,memory.total --format=csv
lmp_gpu -h | sed -n '/Installed packages/,/^List of individual/p'
srun lmp_gpu -sf gpu -pk gpu 1 -in in.lammps -log log.smoke > stdout.smoke 2>&1
grep -E "Loop time|Performance|FOREVERFREE_RUN_COMPLETE" log.smoke

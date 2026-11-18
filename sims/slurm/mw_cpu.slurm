#!/bin/bash
# Screening droplet (mW on frozen coating) on CPU cores.
# The GPU package's sw/gpu gives wrong energies inside pair hybrid (water ran at
# 380 K, PE 3x too weak), so the screening tier uses CPU pair styles.
# The only CARC LAMMPS build with MANYBODY (sw) is lammps-gpu, which needs libcuda,
# so this still runs on a GPU node, just without -sf gpu.
#   sbatch sims/slurm/mw_cpu.slurm runs/mw_ch3_cpu
#SBATCH --job-name=ff-mw-cpu
#SBATCH --account=anakano_429
#SBATCH --partition=gpu
#SBATCH --gres=gpu:1
#SBATCH --ntasks=8
#SBATCH --cpus-per-task=1
#SBATCH --mem=8G
#SBATCH --time=01:00:00
#SBATCH --output=logs/slurm/%x_%j.out

set -euo pipefail
RUN_DIR=${1:?usage: sbatch mw_cpu.slurm runs/<name>}
module purge
module load gcc/13.3.0 lammps-gpu/20240829
cd "$RUN_DIR"
start=$(date +%s)
srun lmp_gpu -in in.lammps -log log.lammps > stdout.txt 2>&1
end=$(date +%s)
echo "{\"wall_seconds\": $((end - start)), \"cpu_cores\": $SLURM_NTASKS, \"core_hours\": $(awk "BEGIN{print ($end-$start)*$SLURM_NTASKS/3600}"), \"slurm_job_id\": \"$SLURM_JOB_ID\"}" > timing.json
cat timing.json
grep -E "Performance|FOREVERFREE_RUN_COMPLETE" log.lammps

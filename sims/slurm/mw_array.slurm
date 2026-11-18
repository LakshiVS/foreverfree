#!/bin/bash
# Many mW screening droplets as one job array; line N of the list file is task N.
#   sbatch --array=0-11 sims/slurm/mw_array.slurm runs/v4_list.txt
# CPU pair styles (sw/gpu is wrong inside pair hybrid); a GPU node only because
# the one CARC LAMMPS build with MANYBODY (lammps-gpu) needs libcuda to start.
#SBATCH --job-name=ff-mw-array
#SBATCH --account=anakano_429
#SBATCH --partition=gpu
#SBATCH --gres=gpu:1
#SBATCH --ntasks=8
#SBATCH --cpus-per-task=1
#SBATCH --mem=8G
#SBATCH --time=01:30:00
#SBATCH --output=logs/slurm/%x_%A_%a.out

set -euo pipefail
LIST=${1:?usage: sbatch --array=0-N mw_array.slurm runs/<list>.txt}
RUN_DIR=$(sed -n "$((SLURM_ARRAY_TASK_ID + 1))p" "$LIST")
module purge
module load gcc/13.3.0 lammps-gpu/20240829
cd "$RUN_DIR"
start=$(date +%s)
srun lmp_gpu -in in.lammps -log log.lammps > stdout.txt 2>&1
end=$(date +%s)
echo "{\"wall_seconds\": $((end - start)), \"gpu_hours\": $(awk "BEGIN{print ($end-$start)/3600}"), \"cpu_cores\": $SLURM_NTASKS, \"slurm_job_id\": \"${SLURM_ARRAY_JOB_ID}_${SLURM_ARRAY_TASK_ID}\"}" > timing.json
grep -E "Performance|FOREVERFREE_RUN_COMPLETE" log.lammps

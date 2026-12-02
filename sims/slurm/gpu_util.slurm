#!/bin/bash
# GPU utilisation and packing test (exploratory, scaling study add-on).
# The scaling benchmark droplet (built from runs/B_ch3_s1) is run as 1, 2 and 4 concurrent copies on ONE P100,
# with nvidia-smi logging utilisation and memory every second. Aggregate ns/day shows whether one droplet
# leaves the GPU under-used and whether packing several droplets on a GPU raises throughput.
#   sbatch sims/slurm/gpu_util.slurm
#SBATCH --job-name=ff-gpuutil
#SBATCH --account=anakano_429
#SBATCH --partition=debug
#SBATCH --gres=gpu:p100:1
#SBATCH --ntasks=4
#SBATCH --cpus-per-task=1
#SBATCH --mem=32G
#SBATCH --time=00:59:00
#SBATCH --output=logs/gpu_util.txt
set -euo pipefail
# Copies are started directly (not as srun steps): an srun step claims the job's whole GPU, which made the
# first version run the copies one after another. Check: GPU memory must grow with the number of copies.
module purge
module load gcc/13.3.0 lammps-gpu/20240829
STEPS=${STEPS:-20000}
W=runs/gpu_util
rm -rf $W; mkdir -p $W
cp runs/scaling/coeffs.in $W/coeffs.in
nvidia-smi --query-gpu=name --format=csv,noheader | head -1 > $W/gpu.txt
for K in 1 2 4; do
  nvidia-smi --query-gpu=timestamp,utilization.gpu,memory.used --format=csv,noheader,nounits -l 1 > $W/smi_k$K.csv &
  SMI=$!; PIDS=()
  for i in $(seq 1 $K); do
    d=$W/k${K}_$i; mkdir -p $d
    # same input as the scaling case, longer timed run so the GPU log covers minutes, not seconds
    awk -v n=$STEPS '/FOREVERFREE_TIMED_RUN_START/{t=1} t==1 && /^run /{print "run             " n; t=2; next} {print}' \
      runs/scaling/gpu_r1_n1/in.lammps > $d/in.lammps
    (cd $d && lmp_gpu -sf gpu -pk gpu 1 -in in.lammps -log log.lammps > stdout.txt 2>&1) &
    PIDS+=($!)
  done
  for p in "${PIDS[@]}"; do wait $p; done
  kill $SMI 2>/dev/null || true
done
module load python 2>/dev/null || true
.venv/bin/python - <<'P'
import csv, json, re
from pathlib import Path
W = Path("runs/gpu_util"); out = {"note": "Exploratory. Scaling benchmark droplet (20,856 atoms) as 1, 2, 4 concurrent copies on one GPU.",
     "gpu": (W / "gpu.txt").read_text().strip(), "packing": []}
for K in (1, 2, 4):
    ns = []
    for i in range(1, K + 1):
        m = re.findall(r"Performance: ([\d.]+) ns/day", (W / f"k{K}_{i}" / "log.lammps").read_text())
        ns.append(float(m[-1]))
    rows = list(csv.reader(open(W / f"smi_k{K}.csv")))
    util = [float(r[1]) for r in rows if len(r) > 2]
    mem = [float(r[2]) for r in rows if len(r) > 2]
    busy = sorted(util)[len(util) // 10:] if util else []   # drop start-up seconds
    if K > 1 and len(util) > 1.6 * out["packing"][0]["samples"]:
        raise SystemExit(f"{K} copies took {len(util)} s vs {out['packing'][0]['samples']} s for one: they did not run together")
    out["packing"].append({"droplets": K, "ns_per_day_each": ns, "ns_per_day_total": sum(ns),
                           "gpu_util_mean_pct": sum(busy) / len(busy) if busy else None,
                           "gpu_mem_max_mib": max(mem) if mem else None, "samples": len(util)})
base = out["packing"][0]["ns_per_day_total"]
for r in out["packing"]:
    r["throughput_vs_one"] = r["ns_per_day_total"] / base
Path("results/gpu_utilisation.json").write_text(json.dumps(out, indent=2))
print(json.dumps(out["packing"], indent=1))
P
git add -f results/gpu_utilisation.json runs/gpu_util/smi_k*.csv runs/gpu_util/gpu.txt
git commit -qm "GPU utilisation and packing test on one P100, copies run concurrently (1, 2, 4 droplets)" && git pull -q --rebase && git push -q
echo GPU_UTIL_DONE

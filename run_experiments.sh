#!/usr/bin/env bash
# Run the experiments one at a time, in the order the README describes.
#   bash ./run_experiments.sh          # core experiments and their exports
#   bash ./run_experiments.sh --all    # also additional and final experiments
# Experiments take a long time and write new reports to results/.
set -euo pipefail
cd -- "$(dirname -- "$0")"

all=0
for arg in "$@"; do
  case "$arg" in
    --all) all=1 ;;
    *) printf 'Usage: bash ./run_experiments.sh [--all]\n' >&2; exit 1 ;;
  esac
done

python=.venv/bin/python
if [ ! -x "$python" ]; then
  printf 'Dependencies are missing. Run first: bash ./install_dependencies.sh\n' >&2
  exit 1
fi

if [ "$all" -eq 1 ]; then
  bash ./setup_database.sh --hypopg
else
  bash ./setup_database.sh
fi

run() {
  printf '\n==> python -m %s\n' "$*"
  "$python" -m "$@"
}

# Core experiments; matching write, strategy and scale runs follow the new source report.
run experiments.compare_indexes
run experiments.recommend_indexes
if [ "$all" -eq 1 ]; then
  run experiments.compare_controls
fi
run experiments.write_overhead
run experiments.compare_strategies
run experiments.compare_scales
run experiments.compare_selectivity
run experiments.export_results

if [ "$all" -eq 1 ]; then
  # Additional experiments
  run experiments.compare_frequency
  run experiments.compare_skew
  run experiments.compare_tpch --scale 0.1
  run experiments.export_remaining

  # Final experiments
  run experiments.compare_joins
  run experiments.compare_hypopg
  if [ ! -f data/generated/online-retail.zip ]; then
    bash ./download_retail.sh
  fi
  run experiments.compare_retail --file data/generated/online-retail.zip --actual-limit 3
  run experiments.export_final_results
fi

printf '\nAll experiments finished. Reports and figures are in results/.\n'

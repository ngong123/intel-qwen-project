"""
Main benchmark entry point.

Usage:
  python run_benchmark.py                  # run all configs + all tasks
  python run_benchmark.py --configs baseline iter1_prompt_opt
  python run_benchmark.py --tasks simple medium
  python run_benchmark.py --help

Results are written to benchmark/results/benchmark_<timestamp>.json
and a summary table is printed to stdout.
"""

import argparse
import sys
import os

# Make benchmark importable from repo root
sys.path.insert(0, os.path.dirname(__file__))

from benchmark.runner import run_all
from benchmark.optimizations.baseline import config as baseline_config
from benchmark.optimizations.iter1_prompt_opt import (
    config as iter1_config,
    patch_task_prompt as iter1_patcher,
)
from benchmark.optimizations.iter2_single_pass import config as iter2_config
from benchmark.optimizations.iter3_ollama_params import config as iter3_config


ALL_CONFIGS = {
    "baseline":        (baseline_config, None),
    "iter1_prompt_opt": (iter1_config, iter1_patcher),
    "iter2_single_pass": (iter2_config, None),
    "iter3_ollama_params": (iter3_config, None),
}

ALL_TASKS = ["simple", "medium", "complex"]

RESULTS_DIR = os.path.join(os.path.dirname(__file__), "benchmark", "results")


def main():
    parser = argparse.ArgumentParser(description="openclaw benchmark suite")
    parser.add_argument(
        "--configs",
        nargs="+",
        choices=list(ALL_CONFIGS.keys()),
        default=list(ALL_CONFIGS.keys()),
        help="Which agent configurations to benchmark (default: all)",
    )
    parser.add_argument(
        "--tasks",
        nargs="+",
        choices=["simple", "medium", "complex"],
        default=ALL_TASKS,
        help="Which tasks to run (default: all)",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Suppress per-task progress output",
    )
    args = parser.parse_args()

    configs = [ALL_CONFIGS[c] for c in args.configs]

    print(f"\nOpenclaw Benchmark  --  model: qwen3.5:0.8b")
    print(f"Configs : {args.configs}")
    print(f"Tasks   : {args.tasks}")
    print(f"Results : {RESULTS_DIR}\n")

    run_all(
        configs=configs,
        task_keys=args.tasks,
        results_dir=RESULTS_DIR,
        verbose=not args.quiet,
    )


if __name__ == "__main__":
    main()

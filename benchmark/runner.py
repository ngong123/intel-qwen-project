"""
Benchmark runner — orchestrates running all tasks under all configurations
and collecting structured metrics.
"""

import json
import os
import sys
import time
from pathlib import Path
from typing import List

from benchmark.agent import AgentConfig, CodingAgent
from benchmark.metrics import ResultsLog, TaskResult
from benchmark.tasks import TASKS


def run_config(
    config: AgentConfig,
    task_keys: List[str],
    log: ResultsLog,
    outputs_dir: str,
    prompt_patcher=None,
    verbose: bool = True,
) -> List[TaskResult]:
    """Run all requested tasks under a single agent configuration."""
    agent = CodingAgent(config)
    results = []

    for key in task_keys:
        task = TASKS[key]
        prompt = task["prompt"]
        if prompt_patcher:
            prompt = prompt_patcher(prompt)

        # Only persist generated scripts for the baseline config
        if config.name == "baseline":
            task_slug = key.replace(" ", "_")
            workspace = os.path.join(outputs_dir, task_slug)
            os.makedirs(workspace, exist_ok=True)
        else:
            workspace = None  # tempfile.mkdtemp used inside run_task

        if verbose:
            print(f"\n{'-' * 60}")
            print(f"  Config : {config.name}")
            print(f"  Task   : {task['name']} ({task['complexity']})")
            print(f"{'-' * 60}")

        result = agent.run_task(
            task_name=task["name"],
            task_prompt=prompt,
            workspace=workspace,
        )

        if verbose:
            s = result.summarize()
            print(f"  Done   : {s['total_time_s']:.1f}s | "
                  f"{s['llm_calls']} calls | "
                  f"{s['avg_tok_per_sec']:.1f} tok/s | "
                  f"success={s['success']}")
            # List any Python files the baseline agent wrote
            if workspace and os.path.isdir(workspace):
                written = [f for f in os.listdir(workspace) if f.endswith(".py")
                           and not f.startswith("_tmp")]
                if written:
                    print(f"  Files  : {', '.join(written)} -> {workspace}")

        log.add(result)
        results.append(result)

    return results


def run_all(
    configs,           # list of (AgentConfig, optional prompt_patcher)
    task_keys: List[str],
    results_dir: str,
    verbose: bool = True,
) -> ResultsLog:
    """Run every (config, task) combination and persist results."""
    os.makedirs(results_dir, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    log_path = os.path.join(results_dir, f"benchmark_{stamp}.json")
    outputs_dir = os.path.join(results_dir, f"outputs_{stamp}")
    log = ResultsLog(log_path)

    for config, patcher in configs:
        run_config(
            config, task_keys, log,
            outputs_dir=outputs_dir,
            prompt_patcher=patcher,
            verbose=verbose,
        )

    if verbose:
        log.print_summary()
        print(f"Results saved to   : {log_path}")
        print(f"Baseline scripts   : {outputs_dir}\n")

    return log

"""Metrics collection and reporting for benchmark runs."""

import json
import time
from dataclasses import dataclass, field, asdict
from typing import List, Optional


@dataclass
class CallMetrics:
    """Metrics for a single LLM API call."""
    call_index: int
    prompt_tokens: int = 0
    completion_tokens: int = 0
    # Durations in seconds (converted from Ollama nanoseconds)
    prompt_eval_duration_s: float = 0.0
    eval_duration_s: float = 0.0
    load_duration_s: float = 0.0
    wall_duration_s: float = 0.0
    tokens_per_second: float = 0.0


@dataclass
class TaskResult:
    """Full results for a single task run."""
    task_name: str
    config_name: str
    success: bool
    total_wall_time_s: float = 0.0
    total_prompt_tokens: int = 0
    total_completion_tokens: int = 0
    total_tokens: int = 0
    num_llm_calls: int = 0
    avg_tokens_per_second: float = 0.0
    calls: List[CallMetrics] = field(default_factory=list)
    final_output: str = ""
    error: Optional[str] = None
    timestamp: str = field(default_factory=lambda: time.strftime("%Y-%m-%dT%H:%M:%S"))

    def summarize(self) -> dict:
        return {
            "task": self.task_name,
            "config": self.config_name,
            "success": self.success,
            "total_time_s": round(self.total_wall_time_s, 2),
            "llm_calls": self.num_llm_calls,
            "total_tokens": self.total_tokens,
            "prompt_tokens": self.total_prompt_tokens,
            "completion_tokens": self.total_completion_tokens,
            "avg_tok_per_sec": round(self.avg_tokens_per_second, 1),
            "error": self.error,
        }


class ResultsLog:
    """Accumulates results across runs and writes JSON logs."""

    def __init__(self, log_path: str):
        self.log_path = log_path
        self.results: List[TaskResult] = []

    def add(self, result: TaskResult):
        self.results.append(result)
        self._save()

    def _save(self):
        data = [asdict(r) for r in self.results]
        with open(self.log_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)

    def print_summary(self):
        print("\n" + "=" * 70)
        print(f"{'Task':<20} {'Config':<22} {'Time(s)':>7} {'Calls':>5} {'Tok/s':>7} {'Pass':>4}")  # noqa: E501
        print("-" * 70)
        for r in self.results:
            s = r.summarize()
            ok = "YES" if s["success"] else "NO"
            print(
                f"{s['task']:<20} {s['config']:<22} {s['total_time_s']:>7.1f} "
                f"{s['llm_calls']:>5} {s['avg_tok_per_sec']:>7.1f} {ok:>4}"
            )
        print("=" * 70)
        print()

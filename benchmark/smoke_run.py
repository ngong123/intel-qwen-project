"""Test run, no optimization. Baseline agent on the simple task only."""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from benchmark.agent import CodingAgent
from benchmark.optimizations.baseline import config
from benchmark.tasks import TASKS

task = TASKS["simple"]
agent = CodingAgent(config)

print(f"Running: {task['name']}")
result = agent.run_task(task["name"], task["prompt"])
s = result.summarize()
print(f"Time   : {s['total_time_s']:.1f}s")
print(f"Calls  : {s['llm_calls']}")
print(f"Tok/s  : {s['avg_tok_per_sec']:.1f}")
print(f"Success: {s['success']}")
print(f"Error  : {s['error']}")
print("\nFinal output snippet:")
print(result.final_output[:500])

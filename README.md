# Openclaw Benchmark — Setup & Reproduction Guide

## Prerequisites

- Python 3.9+
- Ollama installed and running
- Qwen 3.5 0.8B model pulled

```bash
ollama pull qwen3.5:0.8b
```

## Setup

```bash
# From the repo root
python -m venv venv

# Windows
venv\Scripts\activate
# macOS/Linux
source venv/bin/activate

pip install requests
```

## Running the benchmark

```bash
# Run all 4 configurations x 3 tasks
python run_benchmark.py

# Run only specific configs
python run_benchmark.py --configs baseline iter1_prompt_opt

# Run only specific tasks
python run_benchmark.py --tasks simple medium

# Suppress per-task progress (just show final table)
python run_benchmark.py --quiet
```

Results are saved as JSON in `benchmark/results/benchmark_<timestamp>.json`.

## Configuration descriptions

| Config | File | Description |
|--------|------|-------------|
| `baseline` | `benchmark/optimizations/baseline.py` | Full system prompt, default Ollama options |
| `iter1_prompt_opt` | `benchmark/optimizations/iter1_prompt_opt.py` | Short prompt + `/no_think` to suppress chain-of-thought |
| `iter2_single_pass` | `benchmark/optimizations/iter2_single_pass.py` | Instructs model to emit all tool calls in one response |
| `iter3_ollama_params` | `benchmark/optimizations/iter3_ollama_params.py` | Smaller context window, CPU thread tuning, disable repeat penalty |

## Test tasks

| Task key | Description | Complexity |
|----------|-------------|-----------|
| `simple` | Create hello.py, print Hello World | Low |
| `medium` | Implement two_sum function | Medium |
| `complex` | Refactor buggy stats function + write unit tests | High |

## Project structure

```
openclaw/
  benchmark/
    agent.py          # Core coding agent (ReAct loop, tool execution)
    tasks.py          # Task prompt definitions
    metrics.py        # Metrics data classes + results log
    runner.py         # Benchmark orchestration
    optimizations/
      baseline.py
      iter1_prompt_opt.py
      iter2_single_pass.py
      iter3_ollama_params.py
    results/          
      outputs_timestamp/   # Directory contains the code that Qwen-generated output we benchmark on. Results are non deterministic s.t. each run will be provided the same prompt in /benchmark/tasks.py but different model-generated output.
      rawlogs/            # Contains condensed terminal output from each benchmark run (same info as JSON)
      benchmark_timestamp # JSON output from each benchmark run

  run_benchmark.py    # CLI entry point
  writeup.md          # Phase 3 write-up
  .env                # Ollama configuration (already set up)
```

## How the agent works

The agent uses a text-based ReAct (Reason-Act-Observe) loop:

1. Send system prompt + user task to `POST /api/chat`
2. Parse response for tool calls (`<write_file>`, `<execute>`, `<run_file>`)
3. Execute tools in a temporary workspace directory
4. Feed tool output back as the next user message
5. Repeat until the model writes `DONE` or no tools are called

Metrics (wall time, tokens/sec, completion tokens) are captured from Ollama's response metadata (`eval_count`, `eval_duration`, `prompt_eval_count`).

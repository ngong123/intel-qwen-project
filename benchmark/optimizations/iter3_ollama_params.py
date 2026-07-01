"""
Iteration 3 — Ollama inference parameter tuning.

Bottleneck targeted: Raw token generation speed (tokens/sec). Reduces the cost of each individual forward pass. Works at the runtime layer.

Ollama exposes several inference-layer knobs that map directly to llama.cpp
parameters.  For a CPU-only 0.8B model the biggest levers are:

  num_ctx (context window):
    Default is model-defined (often 32768 for Qwen3.5).  Our tasks need at
    most ~1500 tokens of context.  A smaller context window reduces the KV
    cache size, which means less memory bandwidth per forward pass.
    → Set to 1024 (covers our longest task comfortably).

  num_thread:
    llama.cpp defaults to all physical CPU cores.  On a hyperthreaded CPU
    this often means half physical cores are used — forcing it to the true
    physical core count avoids HT contention.
    → Set to 4 (conservative value that works across most consumer CPUs;
      for known core counts replace with os.cpu_count() // 2).

  repeat_penalty:
    Disabling the repetition penalty removes a scoring pass over the logit
    vector, saving a small amount of compute per token.
    → Set to 1.0 (disabled).

Combined with iter1 prompt optimisations (short prompt, /no_think, num_predict cap)
this stacks savings from both the inference layer and the application layer.
"""

import os
from benchmark.agent import AgentConfig

SYSTEM_PROMPT = """\
Coding assistant. Emit ALL tool calls to complete the task in ONE response.
Write files, then test. Write DONE at the end.

TOOLS:
<write_file path="f.py">code</write_file>
<execute>code</execute>
<run_file path="f.py"/>
"""

# Use physical core count; default 4 for portability
_phys_cores = max(1, (os.cpu_count() or 4) // 2)

config = AgentConfig(
    name="iter3_ollama_params",
    system_prompt=SYSTEM_PROMPT,
    ollama_options={
        "num_ctx": 1024,            # shrink KV cache --> faster per-token pass
        "num_predict": 512,
        "num_thread": _phys_cores,  # physical cores only, avoid HT overhead
        "repeat_penalty": 1.0,      # disable repetition penalty computation
        "temperature": 0.0,
    },
    max_iterations=3,
)

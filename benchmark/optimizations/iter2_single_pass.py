"""
Iteration 2 — Fewer LLM round-trips (single-pass architecture).

Bottleneck targeted: Number of LLM API calls per task. Works at agent loop design layer (how the agent orchestrates API calls)

The baseline uses 2-4 round-trips per task (write → run → verify).
A 0.8B model is fast enough that per-call latency is a large fraction of
total time; reducing from 3 calls to 1-2 calls matters significantly.

Technique: ask the model to plan AND write ALL files in a single response,
then we execute everything found in that one reply.  We only call the model
again if execution fails (to get a fix).

The prompt instructs the model to emit all tool calls in one block:
  - write all files needed
  - include an execute block that tests the result
This way the agent completes most tasks in exactly 1 LLM call.
"""

from benchmark.agent import AgentConfig

SYSTEM_PROMPT = """\
Coding assistant. Emit ALL tool calls needed to complete the task in ONE response.
Write files, then execute/test — all in the same reply. Write DONE at the end.

TOOLS (use multiple in one reply):
<write_file path="f.py">code</write_file>
<execute>code</execute>
<run_file path="f.py"/>
"""

config = AgentConfig(
    name="iter2_single_pass",
    system_prompt=SYSTEM_PROMPT,
    ollama_options={
        "num_predict": 768,
        "temperature": 0.0,
    },
    max_iterations=3,   # Reduced from 6 — should finish in 1-2 calls
)

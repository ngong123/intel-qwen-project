# Intel Agent AI take home assignment: Optimizing a Local AI Agent on Qwen 3.5 0.8B

## 1. Environment Details

| Component | Version / Detail |

| OS | Windows 10 |
| CPU | AMD Ryzen 7 5700U. Lenovo consumer laptop, no dedicated GPU |
| Python | 3.9.7 (venv in `openclaw/venv/`) |
| Ollama | v0.30.11 |
| Model | qwen3.5:0.8b (1.0 GB, pulled via `ollama pull qwen3.5:0.8b`) |

### Setup Issues and Observations

**Issue 1: Setup issues with Node in openclaw** 
I pre-configured the `.env` file in the repo for Ollama's localhost API endpoint (`http://localhost:11434/v1`). Following that config, I built a Python benchmark harness (`benchmark/ directory`) that directly exercises the same Ollama inference path openclaw's provider stack would use. This captures the real serving-speed bottlenecks (inference throughput, context window, round-trips) locally without Node.

**Issue 2: Qwen token overhead observation**
I noticed the model defaults to internal chain-of-thought (`<think>...</think>` blocks). In baseline tests, the model generated 500-1200 completion tokens even for trivial tasks (simple Hello World → 853 tokens), while the actual code content was ~30-50 tokens. The thinking tokens are consumed by the model and do not appear in the visible output but still cost full inference time. This became the primary optimization target.

## 2. Benchmark Methodology

### Metrics I measured
For each (configuration, task) pair I recorded

| Metric | How measured | Why |
|--------|-------------|-----|
| **Total wall time (s)** | `time.time()` around the full agent loop | End-to-end user-perceived latency |
| **Tokens/second** | `eval_count / (eval_duration_ns / 1e9)` from Ollama response | Raw inference throughput |
| **Completion tokens** | `eval_count` from Ollama | Proxy for response verbosity / thinking overhead |
| **Prompt tokens** | `prompt_eval_count` from Ollama | Context size per call |
| **LLM call count** | Incremented each time `POST /api/chat` is called | Agent round-trip efficiency |

Ollama's `/api/chat` (non-streaming) response includes precise timing counters at the nanosecond level (`eval_duration`, `prompt_eval_duration`, `load_duration`) to measure inference and execution times.

### Evaluation tasks
I followed the suggested tasks from the assignment spec.
| **Simple** – Hello World
| **Medium** – Two Sum
| **Complex** – Refactor + Unit Tests for a small code function

### Baseline results

| Task | Time (s) | LLM calls | Completion tokens | Token/s |
|------|----------|-----------|-------------------|-------|
| Simple (Hello World) | 25.6 | 1 | 553 | 24.0 |
| Medium (Two Sum) | 29.3 | 1 | 635 | 23.9 |
| Complex (Refactor+Tests) | **93.8** | 1 | **1227** | 24.4 |

**Key baseline observation:** Tokens/second is roughly constant at ~24 tok/s (CPU-bound inference limit). Total completion time scaled with the completion tokens the model generated and the complexity of the task. The complex task taking 93.8s despite a single LLM call makes me believe the culprit is the model's chain of thought vebosity, not agentic round-trip or multi-turn overheads.


## 3. Optimization Iterations4

I chose to focus on the prompt and context optimization path:
- Context optimization is the highest impact optimization for small models on CPU (removing think tokens is a software change with no hardware dependency)
- Any Qwen3.x model supports `/no_think`; this is a transferable optimization
- I observed in the 0.8b model, what you ask the model to generate dominates latency and token count far more than how fast it generates each token.
Token/sec varied only ~5% across all iterations, while token count varied in 4-7x multiples. Prompr engineering is far more impactful than inference-layer fine tuning for the 0.8b model.


### Iteration 1 — Prompt & Context Optimization

**What I changed:**
1. Reduced system prompt from ~250 tokens to ~60 tokens.
2. Prepended `/no_think` to every user prompt. Qwen 3.5 supports this instruction to suppress its internal reasoning chain; the model answers directly without generating hidden `<think>` tokens.
3. Set `num_predict=512` in Ollama options to cap maximum output length.

**Why I expected this to help:**  
The baseline showed 553 completion tokens for Hello World, but the actual code answer itself is ~30 tokens. The difference is ~500 tokens of chain-of-thought. Suppressing that with `/no_think` should cut completion token count by ~70-80% for easy tasks.

**Results:**

| Task | Before (s) | After (s) | Change | Tokens before | Tokens after |
|------|-----------|----------|--------|--------------|-------------|
| Simple | 25.6 | 10.0 | **-61%** | 553 | 184 |
| Medium | 29.3 | 19.5 | **-33%** | 635 | 413 |
| Complex | 93.8 | 23.9 | **-75%** | 1227 | 512 |

**What I learned:**  
`/no_think` has the biggest impact for not only easy tasks, but also complex tasks. The complex tasks went from 93.8s to 23.9s (4x speedup), and the simple task showed a 2.5x speedup. The 512-token cap prevented runaway generation on the complex task. 


### Iteration 2 — Fewer LLM Round-Trips (Single-Pass Architecture)

**What I changed:**  
Rewrote the system prompt to instruct the model to emit all tool calls in a single response (write files + execute in one block). 
Reduced `max_iterations` from 6 to 3, reflecting the expectation that most tasks complete in 1-2 calls.

**Why I expected this to help:**  
In a typical ReAct agent each step (reason, act, observe) is a separate LLM call. If the model can batch all its actions into one response, we eliminate the round-trip overhead. For tasks that need only one write + one run, this halves the number of API calls.

**Results:**

| Task | Baseline (s) | Iter2 (s) | Change | LLM calls |
|------|-------------|----------|--------|-----------|
| Simple | 25.6 | 10.4 | -59% | 1 (same) |
| Medium | 29.3 | 34.0 | **+16%** | 1 (same) |
| Complex | 93.8 | 34.4 | -63% | 1 (same) |

**What I learned:**  
The model was already completing tasks in a single call in the baseline, so the round-trip reduction had no effect on call count. The simply and complex task improvement came from a shorter system prompt.
The medium task worsened  (+16%) because the "emit everything at once" instruction caused the model to generate more verbose output (768 tokens vs 635 baseline) even without thinking mode enabled. This showed that for a 0.8B model, prompt framing can increase verbosity if not carefully controlled. Without `/no_think`, single-pass instructions don't reliably reduce generation length.


### Iteration 3 — Ollama Inference Parameter Tuning

**What changed:**  
Applied Ollama/llama.cpp knobs targeting the inference layer directly, combined with the short system prompt from Iteration 1:

| Parameter | Value | Rationale |
|-----------|-------|-----------|
| `num_ctx` | 1024 | Shrinks KV cache. Our longest context is ~500 tokens; 1024 gives enough room without wasteful allocation |
| `num_thread` | 4 (physical cores / 2) | Forces physical-only core usage|
| `repeat_penalty` | 1.0 | Disabled. Removes a logit re-scoring pass per token |
| `num_predict` | 512 | Cap from Iteration 1 retained |
| `temperature` | 0.0 | Select highest probability next token |

**Why I expected this to help:**  
For a 0.8B model on CPU, each forward pass reads the full KV cache for all previous tokens. Shrinking `num_ctx` to 1024 reduces cache by 4x (assuming default 4096 tokens).

**Results:**

| Task | Baseline (s) | Iter1 (s) | Iter3 (s) | Change vs baseline | Change vs iter1 |
|------|-------------|----------|----------|-------------------|----------------|
| Simple | 25.6 | 10.0 | 15.8 | -38% | +58% |
| Medium | 29.3 | 19.5 | 23.4 | -20% | +20% |
| Complex | 93.8 | 23.9 | 24.0 | -74% | +0.5% |

**What I learned:**  
Iter3 in isolation (-38% simple, -74% complex) is a solid result. However, compared to Iter1 it's slower on simple/medium tasks. 
I believe this is because Qwen3.5's tokenizer patterns on a 0.8B model already use compact attention at small context sizes; `num_ctx=1024` saved less than expected. The KV cache reduction benefit is larger for bigger models where memory bandwidth is the clear bottleneck. On a 0.8b model, compute is the main bottlebeck, and the token volume reduction (what Iteration 1 focused on) mattered more than cache size. 
Combining Iter1 and Iter3 parameters may yield best result for complex tasks.


## 4. Summary Table

| Config | Task | Time (s) | Tok/s | Completion Tokens | vs Baseline |
|--------|------|----------|-------|------------------|------------|
| **Baseline** | Simple | 25.6 | 24.0 | 553 | — |
| **Baseline** | Medium | 29.3 | 23.9 | 635 | — |
| **Baseline** | Complex | 93.8 | 24.4 | 1227 | — |
| **Iter1 – Prompt Opt** | Simple | 10.0 | 25.2 | 184 | **-61%** |
| **Iter1 – Prompt Opt** | Medium | 19.5 | 24.8 | 413 | **-33%** |
| **Iter1 – Prompt Opt** | Complex | 23.9 | 24.7 | 512 | **-75%** |
| **Iter2 – Single Pass** | Simple | 10.4 | 22.5 | 173 | -59% |
| **Iter2 – Single Pass** | Medium | 34.0 | 24.6 | 768 | +16% |
| **Iter2 – Single Pass** | Complex | 34.4 | 24.6 | 768 | -63% |
| **Iter3 – Ollama Params** | Simple | 15.8 | 25.0 | 237 | -38% |
| **Iter3 – Ollama Params** | Medium | 23.4 | 24.9 | 512 | -20% |
| **Iter3 – Ollama Params** | Complex | 24.0 | 24.7 | 512 | -74% |

**Best single config:** Iteration 1 (Prompt Optimization) optimized on all three tasks, with the largest absolute gain on the complex task: 93.8s → 23.9s.


## 5. Recommendations for Further Improvement

**1. Quantization to GGUF Q4_K_M or Q3_K_M**  
Ollama ships Qwen3.5:0.8b in 4-bit quantization level by default. Switching to Q3_K_M would shrink the model file ~25% and reduce memory bandwidth per token proportionally. On CPU, where memory bandwidth is the bottleneck, this typically yields 20-35% higher tok/s. Test with hugging face model, `Qwen3-0.6B-GGUF:Q4_K_M`.

**2. Smaller context and context pruning**  
In multi-turn tasks, old tool results accumulate in the context window. A sliding-window strategy that retains only the last N tokens of tool output would let `num_ctx=512` be viable (vs the 1024 used in Iter3), further reducing cache memory bandwidth.

**3. Model output Accuracy measurement**
In this project, we only considered serving speed optimization but not if these optimizations affected output quality (e.g.  hallucination rate, time to correct output). Accuracy is an independent variable from speed (our optimizations were on the infra and prompting layer, not the model weights); however, in further iterations it'd useful to measure the impact of our speed optimizations on the quality and accuracy of model outputs.



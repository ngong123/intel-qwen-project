"""
Coding agent that runs tasks via Ollama API

Uses a text-based ReAct (Reason-Act-Observe) loop:
  - The model writes files and executes Python via XML tags
  - Each tool result is fed back as context for the next step
  - Metrics are captured from Ollama's response metadata
"""

import os
import re
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from typing import List, Optional
import requests
from requests.exceptions import ConnectionError as RequestsConnectionError

from benchmark.metrics import CallMetrics, TaskResult


# Config

@dataclass
class AgentConfig:
    name: str
    model: str = "qwen3.5:0.8b"
    ollama_base: str = "http://localhost:11434"
    max_iterations: int = 6
    system_prompt: str = ""
    ollama_options: dict = field(default_factory=dict)


# Tool execution

def _run_python(code: str, workspace: str) -> str:
    """Execute Python code in a temp file inside the workspace, return output."""
    script = os.path.join(workspace, "_tmp_exec.py")
    with open(script, "w", encoding="utf-8") as f:
        f.write(code)
    result = subprocess.run(
        [sys.executable, script],
        capture_output=True,
        text=True,
        timeout=15,
        cwd=workspace,
    )
    out = result.stdout.strip()
    err = result.stderr.strip()
    if err:
        return f"STDOUT:\n{out}\nSTDERR:\n{err}" if out else f"ERROR:\n{err}"
    return out or "(no output)"


def _run_file(path: str, workspace: str) -> str:
    """Execute a Python file that was written to disk."""
    full = os.path.join(workspace, path) if not os.path.isabs(path) else path
    result = subprocess.run(
        [sys.executable, full],
        capture_output=True,
        text=True,
        timeout=15,
        cwd=workspace,
    )
    out = result.stdout.strip()
    err = result.stderr.strip()
    if err:
        return f"STDOUT:\n{out}\nSTDERR:\n{err}" if out else f"ERROR:\n{err}"
    return out or "(no output)"


def _write_file(path: str, content: str, workspace: str) -> str:
    full = os.path.join(workspace, path) if not os.path.isabs(path) else path
    os.makedirs(os.path.dirname(full) or workspace, exist_ok=True)
    with open(full, "w", encoding="utf-8") as f:
        f.write(content)
    return f"File written: {path}"


# Tool parsing

WRITE_FILE_RE = re.compile(
    r'<write_file\s+path=["\']([^"\']+)["\']\s*>(.*?)</write_file>',
    re.DOTALL | re.IGNORECASE,
)
EXECUTE_RE = re.compile(
    r'<execute>(.*?)</execute>',
    re.DOTALL | re.IGNORECASE,
)
RUN_FILE_RE = re.compile(
    r'<run_file\s+path=["\']([^"\']+)["\']\s*/?>',
    re.DOTALL | re.IGNORECASE,
)
DONE_RE = re.compile(r'\bDONE\b', re.IGNORECASE)

# Matches fenced code blocks: ```python\n...\n``` or ```\n...\n```
CODE_BLOCK_RE = re.compile(r'```(?:python)?\n(.*?)```', re.DOTALL)


def _save_code_blocks(response: str, workspace: str, task_key: str):
    """
    Fallback for when the model responds with markdown code blocks instead of
    tool tags. Extracts all ```python ... ``` blocks and saves them to named
    files in the workspace so the generated code is preserved for review.
    """
    # Filename map based on task keywords in the response
    filename_hints = {
        "hello": "hello.py",
        "two_sum": "two_sum.py",
        "twosum": "two_sum.py",
        "calculate_stats": "stats.py",
        "test_": "test_stats.py",
        "unittest": "test_stats.py",
    }

    blocks = CODE_BLOCK_RE.findall(response)
    saved = []
    for i, block in enumerate(blocks):
        block = block.strip()
        if not block:
            continue
        # Pick filename based on content hints, else fallback to indexed name
        name = f"output_{i + 1}.py"
        lower = block.lower()
        for hint, fname in filename_hints.items():
            if hint in lower:
                name = fname
                break
        path = os.path.join(workspace, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(block + "\n")
        saved.append(name)
    return saved


def _dispatch_tools(response: str, workspace: str) -> Optional[str]:
    """
    Parse all tool calls from the model response and execute them.
    Returns combined tool output, or None if no tools were called.
    """
    results = []

    for path, content in WRITE_FILE_RE.findall(response):
        out = _write_file(path.strip(), content.strip(), workspace)
        results.append(f"[write_file] {out}")

    for code in EXECUTE_RE.findall(response):
        out = _run_python(code.strip(), workspace)
        results.append(f"[execute]\n{out}")

    for path in RUN_FILE_RE.findall(response):
        out = _run_file(path.strip(), workspace)
        results.append(f"[run_file: {path}]\n{out}")

    return "\n\n".join(results) if results else None


# Ollama API call

def _call_ollama(
    messages: List[dict],
    model: str,
    system: str,
    options: dict,
    ollama_base: str,
    call_index: int,
) -> tuple[str, CallMetrics]:
    """Send a chat completion request to Ollama; return (text, CallMetrics)."""
    payload = {
        "model": model,
        "messages": messages,
        "stream": False,
        "options": options,
    }
    if system:
        payload["system"] = system

    wall_start = time.time()
    for attempt in range(3):
        try:
            resp = requests.post(
                f"{ollama_base}/api/chat",
                json=payload,
                timeout=300,
            )
            break
        except RequestsConnectionError:
            if attempt == 2:
                raise
            time.sleep(2 + attempt * 2)
    resp.raise_for_status()
    wall_end = time.time()

    data = resp.json()
    text = data.get("message", {}).get("content", "")

    cm = CallMetrics(call_index=call_index)
    cm.wall_duration_s = wall_end - wall_start
    cm.prompt_tokens = data.get("prompt_eval_count", 0)
    cm.completion_tokens = data.get("eval_count", 0)
    cm.prompt_eval_duration_s = data.get("prompt_eval_duration", 0) / 1e9
    cm.eval_duration_s = data.get("eval_duration", 0) / 1e9
    cm.load_duration_s = data.get("load_duration", 0) / 1e9
    if cm.eval_duration_s > 0:
        cm.tokens_per_second = cm.completion_tokens / cm.eval_duration_s
    return text, cm


# Openclaw

class CodingAgent:
    def __init__(self, config: AgentConfig):
        self.config = config

    def run_task(
        self,
        task_name: str,
        task_prompt: str,
        workspace: Optional[str] = None,
    ) -> TaskResult:
        config = self.config
        if workspace is None:
            workspace = tempfile.mkdtemp(prefix="openclaw_bench_")

        result = TaskResult(
            task_name=task_name,
            config_name=config.name,
            success=False,
        )

        messages = [{"role": "user", "content": task_prompt}]
        total_start = time.time()

        try:
            for i in range(config.max_iterations):
                text, cm = _call_ollama(
                    messages=messages,
                    model=config.model,
                    system=config.system_prompt,
                    options=config.ollama_options,
                    ollama_base=config.ollama_base,
                    call_index=i,
                )
                result.calls.append(cm)
                result.num_llm_calls += 1
                result.total_prompt_tokens += cm.prompt_tokens
                result.total_completion_tokens += cm.completion_tokens

                # Check for completion signal
                if DONE_RE.search(text):
                    result.final_output = text
                    result.success = True
                    break

                # Execute any tool calls
                tool_output = _dispatch_tools(text, workspace)

                if tool_output is None:
                    # No XML tools called — save any markdown code blocks for review
                    _save_code_blocks(text, workspace, task_name)
                    result.final_output = text
                    result.success = True
                    break

                # Append assistant turn + tool results for next iteration
                messages.append({"role": "assistant", "content": text})
                messages.append({"role": "user", "content": f"Tool results:\n{tool_output}"})

            else:
                result.final_output = text if "text" in dir() else ""
                result.success = False
                result.error = "Max iterations reached"

        except Exception as exc:
            result.error = str(exc)
            result.success = False

        result.total_wall_time_s = time.time() - total_start
        result.total_tokens = result.total_prompt_tokens + result.total_completion_tokens

        # Average tokens/sec across all calls that had eval time
        tps_values = [c.tokens_per_second for c in result.calls if c.tokens_per_second > 0]
        if tps_values:
            result.avg_tokens_per_second = sum(tps_values) / len(tps_values)

        return result

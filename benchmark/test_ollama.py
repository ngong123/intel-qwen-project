"""Ollama connectivity test. Port 11434 """
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import requests, json

def test():
    payload = {
        "model": "qwen3.5:0.8b",
        "messages": [{"role": "user", "content": "Reply with exactly: OK"}],
        "stream": False,
        "options": {"num_predict": 20, "temperature": 0},
    }
    r = requests.post("http://localhost:11434/api/chat", json=payload, timeout=60)
    r.raise_for_status()
    data = r.json()
    print("Model reply:", repr(data.get("message", {}).get("content", "")))
    print("Eval tokens:", data.get("eval_count"))
    print("Tok/s:", round(data.get("eval_count", 0) / (data.get("eval_duration", 1) / 1e9), 1))
    print("PASS")

if __name__ == "__main__":
    test()

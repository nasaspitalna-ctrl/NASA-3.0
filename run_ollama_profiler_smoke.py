import json

from brain.ollama_client import OllamaClient
from performance.ollama_profiler import OllamaProfiler

client = OllamaClient(
    model="nasa-qwen-core:1.0",
    timeout=120,
    num_ctx=2048,
    num_predict=64
)

status = client.status()
print("OLLAMA ONLINE:", status.get("online"))
print("MODEL AVAILABLE:", status.get("model_available"))

if not status.get("online") or not status.get("model_available"):
    raise SystemExit("Ollama or required model is unavailable.")

profiler = OllamaProfiler(client)

print("\n=== REAL MODEL REQUEST ===")
result = profiler.profile_chat(
    "Ответь ровно: NASA PROFILER ONLINE"
)

print(json.dumps({
    key: value
    for key, value in result.items()
    if key != "response"
}, indent=2, ensure_ascii=False))

print("\n=== PROFILER STATISTICS ===")
print(json.dumps(profiler.stats(), indent=2, ensure_ascii=False))

if not result.get("success"):
    raise SystemExit("Real Ollama profiling failed.")

print("\nREAL OLLAMA PROFILER TEST: PASS")
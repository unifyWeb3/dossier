"""One LLM for everything: OpenAI-compatible endpoint, temperature 0, disk cache keyed by (model, messages, params)."""
import hashlib, json, os, time, threading
from openai import OpenAI
from dossier.common import ROOT, load_env

load_env()
MODEL = os.environ["LLM_MODEL"]
MAX_TOKENS = 1024
# Thinking switched off (NVIDIA's Nemotron chat template flag); see docs/FRICTION.md.
EXTRA = {"chat_template_kwargs": {"enable_thinking": False}}
PARAMS = {"temperature": 0, "max_tokens": MAX_TOKENS, "extra_body": EXTRA}
CACHE = ROOT / "cache"; CACHE.mkdir(exist_ok=True)
_client = None; _lock = threading.Semaphore(4)

def client():
    global _client
    if _client is None:
        _client = OpenAI(base_url=os.environ["LLM_BASE_URL"], api_key=os.environ["NVIDIA_API_KEY"], max_retries=0, timeout=120)
    return _client

def chat(messages, fresh=False):
    """Returns dict(text, prompt_tokens, completion_tokens, latency_s, cached, finish)."""
    key = hashlib.sha256(json.dumps([MODEL, messages, PARAMS], sort_keys=True).encode()).hexdigest()
    f = CACHE / f"{key}.json"
    if f.exists() and not fresh:
        d = json.loads(f.read_text()); d["cached"] = True; return d
    last = None
    for attempt in range(8):
        try:
            with _lock:
                t = time.time()
                r = client().chat.completions.create(model=MODEL, messages=messages, **PARAMS)
                dt = time.time() - t
            m = r.choices[0].message
            d = {"text": m.content or "", "reasoning": bool(getattr(m, "reasoning_content", None) or getattr(m, "reasoning", None)),
                 "prompt_tokens": r.usage.prompt_tokens, "completion_tokens": r.usage.completion_tokens,
                 "latency_s": dt, "finish": r.choices[0].finish_reason, "cached": False}
            f.write_text(json.dumps(d)); return d
        except Exception as e:
            last = e
            # The free endpoint 429s well before our own concurrency cap; wait it out rather than losing the run.
            rate = "RateLimit" in type(e).__name__ or "429" in str(e)
            time.sleep(min(60, (4 if rate else 1) * 2 ** attempt))
    raise RuntimeError(f"LLM failed after retries: {type(last).__name__}")

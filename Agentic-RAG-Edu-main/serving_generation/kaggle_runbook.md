# Kaggle Generation Server — llama-cpp-python + ngrok (OpenAI-compatible, SSE)

This serves the **generation** model (Gemma-4-E4B, GGUF Q4, thinking-OFF) on a
Kaggle GPU and exposes an **OpenAI-compatible** endpoint over ngrok with full
**SSE streaming**. The laptop web-app backend keeps running retrieval against the
*other* Kaggle tunnel (`serving/`) and only points its generation client here.

Architecture: **Hybrid Edge-Cloud** — laptop runs the FastAPI backend + RAG
orchestration; Kaggle #1 = retrieval engine (`serving/`); Kaggle #2 = this
generation server. Nothing in `generation_service.py` changes structurally; you
only set three env vars on the laptop (Cell 6).

> The web-app's generation client already sends `ngrok-skip-browser-warning: true`
> and an optional `Authorization: Bearer …`, so a free ngrok tunnel + `--api_key`
> work out of the box.

---

## Cell 1 — Install (CUDA build, always matches Kaggle's toolkit)

```python
import os
# Build llama-cpp-python against Kaggle's installed CUDA so all GPU layers load.
# (~8-12 min the first time. Robust: no CUDA-version guessing.)
os.environ["CMAKE_ARGS"] = "-DGGML_CUDA=on"
os.environ["FORCE_CMAKE"] = "1"
!pip -q install llama-cpp-python --no-cache-dir
!pip -q install "pyngrok>=7.0" huggingface_hub requests
```

**Faster alternative** (prebuilt wheel — skip the build): comment out the block
above and run one of these, matching Kaggle's CUDA (`!nvcc --version`):

```python
# !pip -q install llama-cpp-python --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cu124
# !pip -q install "pyngrok>=7.0" huggingface_hub requests
```

Verify the GPU build (should print the Tesla T4 / P100):

```python
!nvidia-smi --query-gpu=name,memory.total --format=csv
```

---

## Cell 2 — Get the GGUF model

**Option A (recommended): a Kaggle dataset.** Download the
`gemma-4-e4b` **Q4_K_M GGUF** once, upload it as a private Kaggle dataset, attach
it to this notebook, and point `MODEL_PATH` at it (no per-run download):

```python
from pathlib import Path
# EDIT to your attached dataset path:
MODEL_PATH = "/kaggle/input/gemma-4-e4b-gguf/gemma-4-e4b-it-Q4_K_M.gguf"
assert Path(MODEL_PATH).exists(), f"GGUF not found: {MODEL_PATH}"
print("model:", MODEL_PATH, f"({Path(MODEL_PATH).stat().st_size/1e9:.2f} GB)")
```

**Option B: download from Hugging Face** (needs an HF token if the repo is gated):

```python
from huggingface_hub import hf_hub_download
from kaggle_secrets import UserSecretsClient
HF_TOKEN = UserSecretsClient().get_secret("HF_TOKEN")   # add in Add-ons ▸ Secrets

MODEL_REPO = "EDIT_ME/gemma-4-E4B-it-GGUF"   # <-- the GGUF repo
MODEL_FILE = "gemma-4-e4b-it-Q4_K_M.gguf"    # <-- the Q4_K_M file
MODEL_PATH = hf_hub_download(repo_id=MODEL_REPO, filename=MODEL_FILE, token=HF_TOKEN)
print("model:", MODEL_PATH)
```

> Use the **instruction-tuned (`-it`) Q4_K_M** GGUF. Don't enable any reasoning /
> "thinking" flag — sending our plain instruction prompt is exactly the
> benchmark's thinking-OFF behaviour.

---

## Cell 3 — Secrets (ngrok token + a shared API key)

```python
from kaggle_secrets import UserSecretsClient
_sec = UserSecretsClient()
NGROK_TOKEN = _sec.get_secret("NGROK_AUTH_TOKEN")     # the real ~48-char token
GEN_API_KEY = _sec.get_secret("KNTU_GEN_API_KEY")     # any string you choose; reuse on laptop
PORT = 8000
```

---

## Cell 4 — Launch the server (background) + wait until the model is ready

```python
import subprocess, sys, time, requests

LOG = "/kaggle/working/gen_server.log"
proc = subprocess.Popen(
    [sys.executable, "-m", "llama_cpp.server",
     "--model", MODEL_PATH,
     "--n_gpu_layers", "-1",       # offload ALL layers to the GPU
     "--n_ctx", "8192",            # room for the numbered-context prompt
     "--host", "127.0.0.1",
     "--port", str(PORT),
     "--api_key", GEN_API_KEY,
     "--model_alias", "gemma-4-e4b"],
    stdout=open(LOG, "w"), stderr=subprocess.STDOUT, text=True,
)

# Poll until the model finishes loading (GGUF Q4 on T4 ≈ 20-60s).
hdr = {"Authorization": f"Bearer {GEN_API_KEY}"}
ready = False
for _ in range(120):
    if proc.poll() is not None:
        raise RuntimeError(f"server exited early — see {LOG}")
    try:
        if requests.get(f"http://127.0.0.1:{PORT}/v1/models", headers=hdr, timeout=3).ok:
            ready = True; break
    except Exception:
        pass
    time.sleep(2)
print("server ready:", ready)
!tail -n 15 {LOG}
```

> If it never becomes ready, `!tail -n 60 /kaggle/working/gen_server.log`. A
> `chat_format`/template error → re-launch adding `--chat_format gemma` to the
> args (forces the Gemma turn template instead of auto-detecting from the GGUF).

---

## Cell 5 — Open the ngrok tunnel + print the laptop config

```python
from pyngrok import ngrok, conf
conf.get_default().auth_token = NGROK_TOKEN
ngrok.kill()                                  # drop any stale tunnel
public = ngrok.connect(PORT, "http").public_url
print("PUBLIC URL:", public)
print("\n--- put these in the laptop backend .env (or set before uvicorn) ---")
print(f"LMSTUDIO_BASE_URL={public}/v1")
print(f"LMSTUDIO_API_KEY={GEN_API_KEY}")
print(f"LMSTUDIO_MODEL=gemma-4-e4b")
```

Local smoke test of streaming straight from Kaggle (should print tokens):

```python
import requests, json
r = requests.post(
    f"http://127.0.0.1:{PORT}/v1/chat/completions",
    headers={"Authorization": f"Bearer {GEN_API_KEY}"},
    json={"model": "gemma-4-e4b",
          "messages": [{"role": "user", "content": "به فارسی سلام کن."}],
          "max_tokens": 64, "stream": True},
    stream=True, timeout=120,
)
for line in r.iter_lines():
    if line and line.startswith(b"data: "):
        data = line[6:]
        if data.strip() == b"[DONE]": break
        delta = json.loads(data)["choices"][0]["delta"].get("content")
        if delta: print(delta, end="", flush=True)
```

---

## Cell 6 — Point the laptop at this server

On the **laptop**, set the three env vars from Cell 5 (PowerShell example) and
restart uvicorn:

```powershell
$env:LMSTUDIO_BASE_URL = "https://<your-ngrok>.ngrok-free.dev/v1"
$env:LMSTUDIO_API_KEY  = "<same value you set for KNTU_GEN_API_KEY in Cell 3>"
$env:LMSTUDIO_MODEL    = "gemma-4-e4b"
python -m uvicorn main:app --reload --port 8888
```

Verify from the laptop (replace the URL and key):

```bash
curl -H "Authorization: Bearer <same value you set for KNTU_GEN_API_KEY in Cell 3>" \
     -H "ngrok-skip-browser-warning: true" \
     https://<your-ngrok>.ngrok-free.dev/v1/models
```

That's it — ask a question in the chat and tokens stream from Kaggle. Retrieval
still comes from the **other** Kaggle tunnel (`serving/`); only generation moved.

---

## Notes & gotchas
- **Two tunnels, two notebooks.** Keep the retrieval `serving/` notebook running
  too; the laptop talks to both (`RAG_REMOTE_URL` = retrieval, `LMSTUDIO_BASE_URL`
  = this one).
- **Free ngrok = new URL each run** → update `LMSTUDIO_BASE_URL` after every
  Cell-5 run (a reserved domain avoids this — same as the retrieval setup).
- **VPN.** Same caveat as retrieval: a فیلترشکن can mangle TLS over ngrok. The
  generation client retries are minimal here, so run the demo with the VPN OFF.
- **Cold first token.** The very first request after load can take a few seconds
  (CUDA graph warm-up); subsequent ones are fast. `LMSTUDIO_TIMEOUT=120` covers it.
- **Keep-alive.** A Kaggle session idles out after a while; re-run the notebook
  to bring the tunnel back, then update the laptop URL.
```

# Kaggle Runbook — RAG Engine Service + ngrok

Run the real Persian RAG retrieval engine on a Kaggle GPU and expose it to your
laptop's web app through an ngrok tunnel.

**Architecture:** `laptop web app (thin client) ──HTTPS/ngrok──► Kaggle FastAPI ──► RAGOrchestrator`.
Generation stays on the laptop (LM Studio) and is wired separately.

---

## 0. One-time prerequisites

1. **Kaggle notebook settings (right panel):**
   - **Accelerator:** GPU T4 ×2 (or P100).
   - **Internet:** **ON** (required for pip, model downloads, and ngrok).
2. **ngrok account (free):** grab your authtoken from
   <https://dashboard.ngrok.com/get-started/your-authtoken>.
3. **Kaggle Secrets** (Add-ons → Secrets) — add:
   - `GITHUB_TOKEN` — to clone the private repo (you already use this).
   - `NGROK_AUTH_TOKEN` — your ngrok authtoken.
   - `RAG_API_KEY` — any random string (e.g. a UUID). The **same** value goes on
     the laptop as `RAG_REMOTE_API_KEY`. This protects the public ngrok URL.
   - `NGROK_DOMAIN` — **strongly recommended.** Claim your free reserved domain
     at <https://dashboard.ngrok.com/domains> (free accounts get ONE, e.g.
     `kntu-rag-aidin.ngrok-free.app`) and store it here. With it, the tunnel URL
     is the **SAME on every run**, so you set the laptop's `RAG_REMOTE_URL`
     once and never touch it again. Without it, ngrok hands out a new random URL
     each run — the #1 cause of "upload error" (the laptop keeps hitting a dead
     old URL).
4. **Docs dataset:** add your `persian-rag-docs` dataset to the notebook
   (Add Input). Note its path, e.g.
   `/kaggle/input/persian-rag-docs/persian-rag-docs/`.

---

## Cell 1 — Clone the repo

```python
import os
from kaggle_secrets import UserSecretsClient

secrets = UserSecretsClient()
GITHUB_TOKEN = secrets.get_secret("GITHUB_TOKEN")

!rm -rf /kaggle/working/project
!git clone -q https://{GITHUB_TOKEN}@github.com/Aidin-Sahneh/Agentic-RAG-Edu.git /kaggle/working/project
print("cloned:", os.path.isdir("/kaggle/working/project/serving"))
```

## Cell 2 — Install dependencies

Kaggle already ships `torch` + `transformers`; do **not** reinstall them (a
version flip can break CUDA). Install only the engine + serving extras:

```python
# engine retrieval deps + serving stack
# hazm==0.12.1 is REQUIRED on Python 3.12 — older hazm raises
# "'Normalizer' object has no attribute 'verbs'" at normalize() time and the
# engine silently falls back to weak normalisation (poor Persian retrieval).
!pip -q install -U hazm==0.12.1
# numpy<2 is REQUIRED: chromadb 0.5.0 uses np.float_, removed in NumPy 2.0
# ("AttributeError: np.float_ was removed"). Pin the verified 1.26.4 set.
!pip -q install "numpy==1.26.4" "chromadb==0.5.0" rank-bm25==0.2.2 sentence-transformers==3.0.0
!pip -q install fastapi uvicorn pyngrok nest_asyncio
print("deps installed")
```

> **IMPORTANT — restart now.** After this cell, **restart the kernel**
> (Run → Restart & clear) so the new hazm AND the numpy 1.26.4 downgrade take
> effect (Python caches already-imported modules — without a restart chromadb
> still sees numpy 2.x and fails). Then continue from Cell 2b.
> pip may print dependency-conflict warnings about numpy — those are safe to ignore.

## Cell 2b — Verify hazm (catches the `verbs` bug BEFORE indexing)

```python
import sys, hazm, numpy
from importlib.metadata import version

print("Python :", sys.version.split()[0])
print("numpy  :", numpy.__version__)         # must be 1.26.x (chromadb 0.5.0 needs <2)
print("hazm   :", version("hazm"))           # must be 0.12.1 (NOT hazm.__version__)
assert numpy.__version__.startswith("1.26"), "numpy must be <2 — restart the kernel!"

n = hazm.Normalizer()
out = n.normalize("يك")            # Arabic ya + kaf
assert out == "یک", "hazm normalization failed!"

import chromadb                     # must import without np.float_ error
print("OK: hazm + numpy + chromadb verified")
```

If this prints `OK:` you are good. If it errors, the engine would fall back to
weak normalisation — fix hazm before continuing.

## Cell 3 — Configure the engine (env vars)

```python
import os, sys

# Make the repo importable and the working dir the repo root (so config/settings.yaml resolves).
sys.path.insert(0, "/kaggle/working/project")
os.chdir("/kaggle/working/project")

from kaggle_secrets import UserSecretsClient
secrets = UserSecretsClient()

# --- point the service at your corpus + secrets ---
os.environ["RAG_DOCS_DIR"]        = "/kaggle/input/persian-rag-docs/persian-rag-docs/"  # <-- adjust
# /tmp (NOT /kaggle/working): Kaggle restores a saved /kaggle/working read-only,
# which makes ChromaDB's SQLite fail with "attempt to write a readonly database".
# /tmp is always writable + fresh each session (perfect for the live-upload demo).
os.environ["RAG_WORK_DIR"]        = "/tmp/kntu_rag_serving"
os.environ["RAG_DEVICE"]          = "cuda"
os.environ["RAG_BATCH_SIZE"]      = "32"
os.environ["RAG_SERVICE_API_KEY"] = secrets.get_secret("RAG_API_KEY")

# DEMO MODE: start with an EMPTY collection so you can upload the corpus live
# from the admin panel (each upload indexes on the spot). Set to "1" (or remove)
# to auto-index RAG_DOCS_DIR on startup instead.
os.environ["RAG_INDEX_SEED"]      = "0"
# When starting empty, also clear any index a previous run left on disk:
if os.environ["RAG_INDEX_SEED"] == "0":
    import shutil; shutil.rmtree(os.environ["RAG_WORK_DIR"], ignore_errors=True)

NGROK_AUTH_TOKEN = secrets.get_secret("NGROK_AUTH_TOKEN")

# Optional reserved domain → a STABLE url every run (set it once on the laptop).
try:
    NGROK_DOMAIN = secrets.get_secret("NGROK_DOMAIN")
except Exception:
    NGROK_DOMAIN = ""

print("docs dir exists:", os.path.isdir(os.environ["RAG_DOCS_DIR"]))
print("ngrok domain   :", NGROK_DOMAIN or "(random url each run)")
```

## Cell 4 — Build the engine + start the server + open the tunnel

`create_app()` loads the embedding + reranker models and indexes the corpus into
that model's Chroma collection — this blocks for ~1–3 min the first time, then is
cached on `/kaggle/working` for the session. The public URL prints at the end.

```python
import time, threading, nest_asyncio, uvicorn
from pyngrok import ngrok, conf

nest_asyncio.apply()

# 1) Build the engine (warm-up: downloads models on first run, then indexes).
from serving.app import create_app
app = create_app()                      # blocks while models load + corpus indexes

# 2) Serve it in a background thread (the notebook keeps its own event loop).
def _serve():
    uvicorn.run(app, host="0.0.0.0", port=8000, log_level="info")

threading.Thread(target=_serve, daemon=True).start()
time.sleep(4)                           # let uvicorn bind the port

# 3) Open the ngrok tunnel. A reserved domain → the SAME url every run.
conf.get_default().auth_token = NGROK_AUTH_TOKEN
ngrok.kill()                            # close any stale tunnel from a previous run
if NGROK_DOMAIN:
    public = ngrok.connect(8000, domain=NGROK_DOMAIN).public_url
else:
    public = ngrok.connect(8000, "http").public_url
print("\n" + "=" * 60)
print("PUBLIC URL :", public)
print("Set on the laptop:  RAG_REMOTE_URL =", public)
print("=" * 60)
```

> With a reserved `NGROK_DOMAIN` this url never changes — set the laptop's
> `RAG_REMOTE_URL` to it ONCE. Without it, copy the new url into the laptop
> after every Cell-4 run, or uploads will hit the dead previous url.

### Cell 4 (alternative) — Cloudflare tunnel (if ngrok is blocked on your network)

If the laptop gets `EOF occurred in violation of protocol` / connection resets
talking to the ngrok url (common on filtered networks — the tunnel is alive from
Kaggle but the laptop can't reach it), swap the **ngrok step 3** above for a
Cloudflare tunnel. It's free, needs no account, and is reachable on many networks
where ngrok is not. Keep steps 1–2 (build engine + uvicorn thread) unchanged.

```python
# Replace ONLY the ngrok block (step 3) with this:
!pip -q install pycloudflared
from pycloudflared import try_cloudflare
public = try_cloudflare(port=8000).tunnel
print("\n" + "=" * 60)
print("PUBLIC URL :", public)          # https://<random>.trycloudflare.com
print("Set on the laptop:  RAG_REMOTE_URL =", public)
print("=" * 60)
```

The `trycloudflare.com` url is random per run (no free static option), so update
the laptop's `RAG_REMOTE_URL` after each Cell-4 run. The Bearer `RAG_API_KEY`
still protects the endpoints, so an open url is fine.

**Diagnose first (from the laptop):**
`curl.exe -H "Authorization: Bearer <RAG_API_KEY>" <url>/health` — if ngrok's url
fails here but the engine is healthy inside Kaggle (Cell 5), your network is
blocking ngrok → use the Cloudflare tunnel (or a VPN).

## Cell 5 — Smoke test (from inside Kaggle)

```python
import os, requests
BASE = public
KEY  = os.environ["RAG_SERVICE_API_KEY"]
H    = {"Authorization": f"Bearer {KEY}"}

print("health :", requests.get(f"{BASE}/health", timeout=30).json())
print("models :", list(requests.get(f"{BASE}/models", headers=H, timeout=30).json()["embedding"]))

r = requests.post(f"{BASE}/search",
                  json={"question": "حداقل واحد لازم برای فارغ‌التحصیلی چقدر است؟", "agent_mode": "rag"},
                  headers=H, timeout=60).json()
print("sources:", len(r["sources"]))
for s in r["sources"][:3]:
    print(f"  - {s['doc_name']}  |  {s['node_path']}  |  score={s['score']}")
```

If `/health` shows `indexed_chunks > 0` and `/search` returns sources, the core
is live. **Keep this notebook running** (don't close the tab) during the demo.

---

## Connect the laptop

On the laptop, in the `backend/` folder (PowerShell):

```powershell
$env:RAG_REMOTE_URL     = "https://<your-ngrok-id>.ngrok-free.app"   # from Cell 4
$env:RAG_REMOTE_API_KEY = "<same RAG_API_KEY value>"
python -m uvicorn main:app --reload --port 8888
```

Quick ping from the laptop (new PowerShell):

```powershell
curl.exe -H "Authorization: Bearer <RAG_API_KEY>" https://<your-ngrok-id>.ngrok-free.app/health
```

Now open the web app → log in as `supervisor` → ask a question. Sources come from
the **real engine on Kaggle**. The answer text is the honest "generation pending"
placeholder until LM Studio is wired. If Kaggle drops, the app auto-falls back to
the built-in mock — no crash.

---

## Switching models from the admin panel

- **System Settings → embedding model** → the service rebuilds into that model's
  own Chroma collection (`persian_rag__<model>`) and re-indexes if it's the first
  time. The PUT `/settings` response carries `requires_reindex: true`.
- **Reranker / weights / top-k** → applied in place, **no re-index**.
- A model that fails to load does **not** crash the service: the previous engine
  stays live and the error is returned (construct-then-swap).

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| `pyngrok` "auth required" | `NGROK_AUTH_TOKEN` secret missing/wrong. |
| `ERR_NGROK_105` "does not look like a proper authtoken" | The secret holds the wrong value. A real ngrok authtoken is ~48 chars (e.g. `2ab...XYZ`), not a short `cr_...` string. Copy it from <https://dashboard.ngrok.com/get-started/your-authtoken> into the `NGROK_AUTH_TOKEN` secret. |
| `'Normalizer' object has no attribute 'verbs'` (flood) | Wrong hazm version. Run Cell 2 (`hazm==0.12.1`), **restart the kernel**, verify with Cell 2b. |
| `np.float_ was removed in the NumPy 2.0 release` (on `import chromadb`) | Kaggle has NumPy 2.x; chromadb 0.5.0 needs <2. Cell 2 pins `numpy==1.26.4` — **restart the kernel** after it so the downgrade loads, then re-run. |
| `EOF occurred in violation of protocol (_ssl.c…)` on the laptop during upload/search | The laptop↔ngrok TLS connection dropped. Usually (a) the tunnel died — re-run Cell 4, copy the NEW url into the laptop's `RAG_REMOTE_URL`; or (b) a transient ngrok blip — the web app now retries automatically, and the admin "reprocess" (⟳) button re-sends the doc. Diagnose from the laptop: `curl.exe -H "Authorization: Bearer <RAG_API_KEY>" https://<url>/health` — if that fails too, the tunnel/URL is stale. |
| ngrok "tunnel session limit" | Free tier = 1 tunnel. Run `ngrok.kill()` then reconnect; close other ngrok sessions. |
| `/health` `indexed_chunks: 0` | `RAG_DOCS_DIR` is wrong or has no `.md` files. Re-check the dataset path in Cell 3. |
| `401` from the laptop | `RAG_REMOTE_API_KEY` (laptop) ≠ `RAG_API_KEY` (Kaggle). |
| Slow first search | First call after a model switch loads the model + may index; subsequent calls are fast. |
| Tunnel died after idle | Kaggle interactive sessions stop after ~20 min idle / ~9–12 h max. Keep the tab active; re-run Cell 4 to get a fresh URL (then update `RAG_REMOTE_URL`). |
| Want to force a clean re-index | `POST /index` (drops + rebuilds the current model's collection). |

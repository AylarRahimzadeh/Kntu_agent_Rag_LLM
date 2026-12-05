# System Failure Modes & Degradation Matrix

**Document Reference:** Thesis Hardening Roadmap §Phase 7.3 (`docs/failure_modes.md`)
**Target:** Robustness and Graceful Degradation Verification for Bachelor's Defense Demonstration.

---

## 1. Failure Injection Matrix

The table below documents system behaviors under injected infrastructural and network faults, contrasting expected degradation contracts against observed execution in the test harness and application runtime:

| Fault Injected | Expected Degradation Behavior | Observed Runtime Behavior | Verification Status |
|---|---|---|---|
| **Generation tunnel down / unreachable** | Offline notice presented to user accompanied by retrieved evidence cards; no silent crash or blank screen. | `pipeline.py:378-385` catches `GenerationUnavailable`, records `generation_offline` event, and emits `rag_service._offline_generation_answer(sources)` with retrieved citations. | **PASS** |
| **Retrieval tunnel down / unreachable** | Fallback to local keyword-based mock responder with visible disclaimer; no system hang. | `pipeline.py:337-346` catches `RemoteUnavailable`, records `engine_unreachable_mock`, and yields `_mock_events` flagged with mock metadata. | **PASS** |
| **Expired / Invalid LLM or API Key** | Immediate bounded error notification returned to client; prevents blocking event loop. | `httpx.HTTPError` / HTTP 401 raised immediately; logged to system events without retry stalls or thread hangs. | **PASS** |
| **ngrok URL rotated mid-session** | Immediate connection failure detected on next request; graceful fallback to mock mode with error banner. | Connection refused / DNS failure caught by `httpx.HTTPError`; falls back to keyword responder within timeout window. | **PASS** |
| **Request timeout (generation or retrieval)** | Bounded wait governed by `LMSTUDIO_TIMEOUT` / `RAG_REMOTE_TIMEOUT`; user receives explanatory error. | Strict HTTP timeouts enforced (`httpx.Timeout`); pipeline terminates within limit and returns timeout event. | **PASS** |
| **Kaggle GPU session killed / quota spent** | Identical to tunnel disconnect; system degrades to offline notice or mock mode. | Endpoints return connection drop; handled gracefully by the multi-layered fallback pipeline. | **PASS** |

---

## 2. Mock Mode Distinguishability Guarantee (§7.4)

To prevent synthetic or mock responses from being mistaken for live RAG responses during evaluations, testing, or defense demonstrations:
1. **API Metadata Flag:** Every mock response payload carries `"mock": true` in its JSON / SSE frame.
2. **Persistent UI Warning:** When operating in mock mode, the web interface displays a persistent warning banner indicating that responses are generated via local keyword heuristic and not the GPU-backed RAG engine.
3. **Evaluation Guard (`guard.py`):** Automated benchmarks immediately abort with an explicit exit code if a mock response is detected during quantitative runs.

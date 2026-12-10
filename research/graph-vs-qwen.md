# BAYC chat comparison: deterministic graph and Qwen A3B

The graph and Python pricing engine are the reference for sales, bid caps and time cutoffs. Qwen can help turn unfamiliar phrasing into those queries, or explain their results. The meaningful comparison is whether it improves question coverage while preserving the same facts and restrictions.

## Results from the Dec. 8 snapshot

| Case | Verified graph or Python result | Model-side evidence |
|---|---|---|
| #4113, 60-day downside bid ceiling | 5.10 WETH at the low comp and 5.49 WETH at the test listing | Live run (`qwen/qwen4-35b-a3b`, Dec. 9): classified paraphrase to `bid_screen`, deterministic answer, exact match, `checks_passed`. |
| Diamond Stud comps through Dec. 2 UTC | Includes #5149 at 9.50 ETH on Dec. 1. Excludes #3111's Dec. 3 sale. | Live run: classified to `comps` with the cutoff preserved, exact match, `checks_passed`. |
| #6452 graph through Dec. 2 UTC | Excludes the Dec. 3 batch fill and subsequent resale. | Mock classifier omitted the cutoff; the router recovered it from the prompt and produced the exact deterministic answer. |
| #6452 at 17:00 UTC Dec. 3, using the later bundled tape | Includes the 5.73 ETH fill at 16:16 UTC. Excludes the 6.45 ETH resale at 18:55 UTC. | The chat directs exact-time replays to the graph CLI. No model judgment is used for these cutoffs. |
| Same 17:00 market cutoff with knowledge cutoff also at 17:00 UTC Dec. 3 | No known edges for #6452 in the supplied tape. The bundled tape has a later assumed capture date. | The same graph rule applies with either backend. |

An early historical freeform cutoff also excluded later market rows and the current watchlist from the model context in the fixture test. Query rows are serialized as JSON fields so a model can read approved evidence. A fixture response tests the wiring and does not measure Qwen's routing accuracy.

## Run the two experiments

See [Experiments](../experiments/README.md) for the fixed prompt set and model configuration. **exp-bayc-1** compares the deterministic graph to OpenRouter. **exp-bayc-2** compares the same configured Qwen model through the local and OpenRouter backends on identical initial prompts.

**Current status:** Live runs measured on Dec. 9 at merged revision `8ddffc8`.

- **exp-bayc-1** (`qwen/qwen4-35b-a3b` on OpenRouter): all 4 cases `checks_passed` with `exact_graph_match` — paraphrased prompts routed to the byte-identical deterministic answers. ~2.3–9.8 s per call, 150–303 completion tokens, ~$0.00012–0.00018 per call. Report: `output/experiments/merged-exp1-qwen4.json`.
- **exp-bayc-2** (`qwen4-35b-a3b-ud-q4km` local vs `qwen/qwen4-35b-a3b` OpenRouter): all 4 cases `first_prompt_match` and `exact_answer_match`, `checks_passed` on both arms — the local UD Q4_K_M build behaves identically to the cloud model on this task. Report: `output/experiments/merged-exp2-qwen4.json`.

Caveat: `max_tokens` ≤ 512 starves reasoning-heavy models — Qwen3.6 exhausted the cap on reasoning and returned empty answers before the cap was scoped to the local arm only (PR #7).

## Local backend configuration

| Setting | Value |
|---|---|
| Served model ID | `qwen4-35b-a3b-ud-q4km` (Qwen4-35B-A3B MoE, 56.4B total / ~3B active) |
| Format | GGUF, Unsloth Dynamic Q4_K-M, 35.2 GB |
| Server | llama.cpp server (build b13019), MTP speculative decoding on |
| Serving context | 8,192 tokens (model trained to 1M) |
| Endpoint | LAN-hosted OpenAI-compatible `/v1` URL, keyless, network-restricted |
| Usage rules | `max_tokens` ≤ 512, 60 s timeout, ≤ 1 retry |
| Toolkit wiring | `local_transport()` in `llm_chat.py`; key via `local_llm_key()` → swarm_auth (None here — the endpoint needs none) |
| Toolkit overrides | `--local-model`, `--local-url` flags or `LOCAL_MODEL` / `LOCAL_LLM_BASE_URL` in `config.py` / `--env-file` |

## Observed speed (exp-bayc-2, 4 calls per arm)

Per-call completion_tokens / elapsed (includes prompt eval and TTFT):

- Local: 34.3–46.5 tok/s, ~41 avg
- OpenRouter: 26.8–189.2 tok/s, highly variable across providers

**Comparison to a dedicated serving bench on the same model and host:** a separate llama.cpp characterization bench measured 48.9 tok/s generation without MTP and 53–75 tok/s with MTP, and ~1,266 tok/s prompt processing (pp512) with GPU matrix acceleration on. Our ~41 tok/s sits below that range because our metric folds ~1,100-token prompt processing and network hop into elapsed, and n=4 is small — not evidence of a regression. For a like-for-like generation number, use a fixed-protocol serving bench, not this experiment.

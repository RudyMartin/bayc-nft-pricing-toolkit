# BAYC chat comparison: deterministic graph and Qwen A3B

The graph and Python pricing engine are the reference for sales, bid caps and time cutoffs. Qwen can help turn unfamiliar phrasing into those queries, or explain their results. The meaningful comparison is whether it improves question coverage while preserving the same facts and restrictions.

## Results from the Dec. 8 snapshot

| Case | Verified graph or Python result | Model-side evidence |
|---|---|---|
| #4113, 60-day downside bid ceiling | 5.10 WETH at the low comp and 5.49 WETH at the test listing | Live Qwen run pending. |
| Diamond Stud comps through Dec. 2 UTC | Includes #5149 at 9.50 ETH on Dec. 1. Excludes #3111's Dec. 3 sale. | Live Qwen run pending. |
| #6452 graph through Dec. 2 UTC | Excludes the Dec. 3 batch fill and subsequent resale. | Mock classifier omitted the cutoff; the router recovered it from the prompt and produced the exact deterministic answer. |
| #6452 at 17:00 UTC Dec. 3, using the later bundled tape | Includes the 5.73 ETH fill at 16:16 UTC. Excludes the 6.45 ETH resale at 18:55 UTC. | The chat directs exact-time replays to the graph CLI. No model judgment is used for these cutoffs. |
| Same 17:00 market cutoff with knowledge cutoff also at 17:00 UTC Dec. 3 | No known edges for #6452 in the supplied tape. The bundled tape has a later assumed capture date. | The same graph rule applies with either backend. |

An early historical freeform cutoff also excluded later market rows and the current watchlist from the model context in the fixture test. Query rows are serialized as JSON fields so a model can read approved evidence. A fixture response tests the wiring and does not measure Qwen's routing accuracy.

## Run the two experiments

See [Experiments](../experiments/README.md) for the fixed prompt set and model configuration. **exp-bayc-1** compares the deterministic graph to OpenRouter. **exp-bayc-2** compares the same configured Qwen model through the local and OpenRouter backends on identical initial prompts.

**Current status:** The graph cases and mocked routing ran locally. No OpenRouter inference or local A3B inference was performed in this environment. Live accuracy, latency, and cost remain unmeasured.

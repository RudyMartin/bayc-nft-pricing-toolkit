# BAYC chat experiments

| Experiment | Arms | Question |
|---|---|---|
| **exp-bayc-1** | Deterministic graph/Python and OpenRouter Qwen | Can Qwen route the trader's wording and preserve the graph's evidence, numbers, and cutoff? |
| **exp-bayc-2** | Local Qwen and OpenRouter Qwen, with graph reference answers for scoring | How do the two deployment paths differ on identical questions and evidence? |

## Set the models

Set the two model IDs independently. These PowerShell examples use the OpenRouter default and a placeholder for the local server's advertised ID.

```powershell
$env:OPENROUTER_MODEL = 'qwen/qwen3.6-35b-a3b'
$env:LOCAL_MODEL = '<server ID for Qwen3.6-35B-A3B>'
$env:LOCAL_LLM_BASE_URL = 'http://127.0.0.1:8080/v1'
```

The runner and the chat also accept `--openrouter-model` and `--local-model` overrides. For a same-model comparison, verify that the local alias actually serves **Qwen3.6-35B-A3B**. Record the local checkpoint revision, quantization, and serving settings alongside the results. A matching family name does not establish identical weights or runtime settings.

## Run from the repository root

```bash
python -m experiments.run_bayc exp-bayc-1 --baseline-only
python -m experiments.run_bayc exp-bayc-1
python -m experiments.run_bayc exp-bayc-2
```

The baseline-only command runs offline. The other two commands explicitly call OpenRouter and may incur charges. `exp-bayc-2` sends the same initial classification messages to each backend and records hashes to verify the match. If the two classifiers choose different routes, the later messages may diverge. That divergence is part of the end-to-end result and is visible in the call hashes. The graph reference uses a canonical query for each trader prompt.

JSON reports under `output/experiments/` contain the answers, selected and reported model IDs where available, source snapshot hashes, wall-clock request times, usage returned by the provider, and basic checks for required and forbidden text. Exact graph agreement is useful but can miss equivalent wording. Review disagreements for incorrect routes, numbers, or cutoffs. Request failures are recorded separately from completed answers.

The initial graph baseline is documented in [Graph vs. Qwen](../research/graph-vs-qwen.md). Live model results remain pending.

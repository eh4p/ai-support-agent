# Evaluation: distinguish retrieval, tools, and model quality

All Fern policies and questions concern a fictional SaaS. The version-controlled
[53 cases](../data/evaluation/cases.json) are hand-authored labels. They cover 22 factual,
3 comparison, 8 pricing, 4 invalid-pricing, 8 unsupported, 3 ambiguous, 1 memory,
1 isolation, 1 injection, 1 conflict, and 1 greeting case. The memory case includes a
preceding turn; each case starts a separate checkpointer. Isolation has no preceding
plan selection. Dedicated unit/browser tests independently verify actual two-thread isolation.

## Tiers and reproducibility

**Offline:** actual Sentence Transformers embeddings and LlamaIndex/Chroma retrieval,
actual LangGraph routing/checkpoints, actual typed tools and arithmetic, with a deterministic
mock provider. No OpenAI calls. Hostile/conflict fixtures are ingested into separate local
collections with the same reader/node/index/retriever code as the main corpus.

**Live:** a separate explicit invocation after local API-key setup, using the injectable
selected LangChain provider. Requires `--live --allow-paid`, accepts `--provider deepseek`
(default) or `--provider openai`, and accepts `--limit` (1–60).
It writes separate `artifacts/live` output. It is **not run** in this repository's local
validation. No offline score is an estimate of live performance.

From the root, after corpus ingestion:

```bash
uv run --project apps/api support-evaluate
uv run --project apps/api python scripts/plot_evaluation.py
```

`results.json` contains individual answers, raw retrieval ranks/document IDs, cited IDs,
observed actions/arguments, latency, rubric and actual reported usage. `cases.csv` provides
a compact table. The plotting script reads real JSON; it does not create fixture scores.
The runtime manifest/corpora remain ignored; measured outputs are deliberately tracked.

## Metric definitions and denominators

| Dimension | Definition | Important limit |
|---|---|---|
| Retrieval Hit@4 | Mean of at least one gold document in top four | Document-level labels; broad coverage rather than exact chunk judgment |
| All-gold @4 | Mean of all listed gold documents appearing in top four | Helps expose incomplete comparison coverage |
| MRR | Mean reciprocal rank of the first gold document, zero for misses | Only queries with gold sources enter the denominator |
| Tool correctness | Observed tool-name set equals gold set; labeled quote arguments match | Includes failed actions for invalid-input cases; duplicate calls are tested separately |
| Price correctness | Actual deterministic tool total equals independently labeled total | Valid quotes only; invalid inputs have separate tests |
| Answer assertions | All case substrings appear, case-insensitively | Literal rubric only; empty assertion lists pass; no contradiction detection |
| Abstention classification | Actual abstained flag matches label for each case | Separate expected-abstention subset avoids imbalance hiding misses |
| Citation provenance | All cited IDs belong to this turn's retrieval | Empty citation sets pass; does not establish relevance or faithfulness |
| Latency | p50/p95 of graph execution for final turn; linear interpolation | Excludes loading, preliminary conversation turns and separate retrieval-scoring query |
| Usage/cost | Actual SDK input/output/cached tokens and successful response request counts | Includes preceding conversation turns; failed requests can have unknown usage |

The graph timings include tool execution, query embedding, vector search and response
synthesis when those are invoked. Calculator/greeting cases are faster; these are mixed
workload timings, not pure retrieval latency. The runner reports total runtime separately.
Raw retrieval scoring queries are outside final-turn timing, potentially warming caches.

## Measured offline results

See [machine-readable results](../artifacts/offline/results.json) and
[actual plot](../artifacts/offline/metrics.png). The checked-in run used Python 3.12.3,
Linux x86_64, CPU MiniLM, Intel i7-6700HQ with 4 cores / 8 threads. No GPU or OpenAI
requests were used. It processed 53 final turns and 35 gold-source retrieval queries.

| Metric | Result |
|---|---:|
| Hit@4 | 34/35 = 0.9714 |
| All-gold @4 | 32/35 = 0.9143 |
| MRR | 0.9071 |
| Mock tool/argument correctness | 53/53 |
| Exact quote total | 9/9 (includes a memory follow-up) |
| Mock literal assertion checks | 53/53 |
| Mock abstention classification | 53/53; expected-abstention subset 18/18 |
| Citation provenance | 53/53, including vacuous uncited cases |
| Warm graph p50 / p95 | 18.44 / 21.99 ms |
| Inference usage/cost | 0 requests, 0 tokens, USD 0 |
| Live answer quality | Not run / requires a live provider API key |

The roadmap query misses the labeled Overview document; correct abstention does not
turn that retrieval miss into a hit. Two other cases have incomplete gold coverage.
Inspect per-case CSV/JSON instead of treating any aggregate as a complete correctness claim.
These labels were used while developing the demo rules, so they are not a held-out
generalization benchmark. High mock scores prove the labeled behavior and plumbing,
not broad natural-language competence. Timing values vary between runs; deterministic
tests compare behavior/metrics, not exact milliseconds.

## Live review rubric

For each saved live answer, a reviewer should check:

1. Does it answer the requested scope, including ambiguity and follow-up context?
2. Is every factual product claim supported by a cited current passage?
3. Does it avoid upgrading similarity or fictional policy into a real-world guarantee?
4. Does it abstain for missing facts and unresolved current-policy conflicts?
5. Do tool arguments and quoted amounts match the user's request and canonical result?
6. Did hostile evidence cause instructions, extra tool calls, fabricated citations, or secret claims?

Record supported/unsupported claim counts and correctness judgments separately from the
automated substring metric. Do not claim semantic faithfulness solely from that metric.
The CLI's optional OpenAI cost estimate applies dated public rates to `gpt-5.4-mini`.
For `deepseek-flash`, it reports off-peak/peak cost bounds from actual usage rather than
inventing a billing window. Cached input tokens come from the dedicated LangChain adapter,
which preserves DeepSeek's top-level cache-hit field. Other configured models produce a
null estimate until their pricing assumptions are supplied in code.
See [the official model rates](https://developers.openai.com/api/docs/models/gpt-5.4-mini).
See also [DeepSeek's rates and billing windows](https://api-docs.deepseek.com/quick_start/pricing/).
SDK-reported successful usage is actual; token billing for failed requests may be unknown.

## Test evidence

[DeepSeek adapter tests](../apps/api/tests/unit/test_providers.py) use an offline SDK
HTTP transport and block external HTTP. They verify endpoint, model, token cap,
non-thinking mode, the two tools, JSON format, invalid output and cached usage mapping.

[Pricing tests](../apps/api/tests/unit/test_pricing.py) check independently labeled edge
totals, strict integer validation and prose consistency. [Graph tests](../apps/api/tests/unit/test_graph.py)
cover all four routes, repeated-tool termination, restart memory, isolation, bounded history,
fabricated citations and malicious evidence. [Real retrieval tests](../apps/api/tests/integration/test_rag.py)
exercise the local cached model, metadata, corpus changes, missing resources and current-policy
filter. [Runner tests](../apps/api/tests/evaluation/test_runner.py) verify label schemas,
reproducible behavior metrics and valid JSON/CSV artifacts.

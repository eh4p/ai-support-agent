# ADR 001: Local AI boundaries with two tools

Status: accepted. Date: 2026-10-14.

Provider update: DeepSeek Flash is recommended for lower published token costs, while
OpenAI remains selectable. Reuse the live decision/synthesis boundary and use each
provider's official LangChain integration. DeepSeek's JSON-object responses receive local
Pydantic validation; its thinking mode is disabled. Mock mode remains the default before
credentials. No extra retrieval pipeline or hosted tracing is introduced.

Use LlamaIndex for ingestion and retrieval, LangChain for model/prompt/tool integration,
and LangGraph for explicit orchestration. The libraries each have a separate job; no
second retrieval chain duplicates LlamaIndex. Keep the FastAPI layer to validation,
dependency lifetime, error mapping, and response serialization. Next.js renders HTTP data.

Use local MiniLM CPU embeddings and persistent Chroma to keep all indexing and retrieval
free of OpenAI charges. A first model download needs internet. This sacrifices embedding
quality and large-scale search features for an inspectable small-corpus implementation.

Use integer cents and Decimal arithmetic against one versioned JSON source. Generate its
price prose and check consistency. Quote whole-month pre-tax subscriptions only; unknown
proration and taxes require abstention. Price totals come from Python even in live mode.

Choose SQLite checkpointing over in-memory-only chat because it adds one small local file
and makes restart behavior demonstrable. Serialize local requests; do not add a database
server. Checkpoints need manual local retention management for longer-running use.

Use request/response chat and two core tools. Omit paid HTTP evaluation, hosted tracing,
deployment, auth, and streaming. A mock demonstrates integration before credentials, but
cannot stand in for live quality evidence. Future additions require measured shortcomings.

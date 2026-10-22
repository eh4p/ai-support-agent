# Architecture and evidence boundaries

Fern is fictional. The application is a local portfolio project, not a production service.
The HTTP boundary separates Next.js presentation from Python business and AI logic.
The complete diagrams and quick start are in the root [README](../README.md).

## Ownership and data flow

| Boundary | Producer | Consumer | Contract |
|---|---|---|---|
| Chat | FastAPI schemas | TypeScript client | OpenAPI `ChatRequest` / `ChatResponse`; mirrored `apps/web/src/types/api.ts` |
| Evidence | LlamaIndex retriever | Graph synthesis | `Source`: stable chunk ID, document ID, title, section, path, snippet, similarity |
| Tool invocation | LangChain model/mock | Graph execution | Two Pydantic argument schemas; no arbitrary functions |
| Quote | Canonical pricing JSON | Calculator + generated Markdown | Positive integer USD cents; version; Basic and Pro |
| Memory | LangGraph checkpoints | Next request for the same thread | SQLite checkpoints keyed by opaque `thread_id` |

`create_app()` does not initialize embeddings or live API clients at import time. FastAPI's lifespan
loads one persistent Chroma client, one CPU Sentence Transformer, one LlamaIndex vector
index, and one graph. Missing local resources degrade `/health` and return an actionable
503 for chat. Missing credentials do not prevent API startup or OpenAPI browsing.
The selected LangChain model is constructed only when the first live question is invoked.
DeepSeek is the recommended live option (`AI_PROVIDER=deepseek`, `deepseek-flash`), with
OpenAI retained for comparison. Each provider uses its own ignored local credential.
The API's provider enum is mirrored in TypeScript as `mock | openai | deepseek`.
DeepSeek uses the dedicated `ChatDeepSeek` adapter with thinking disabled, native tool
calls and JSON-object synthesis validated by Pydantic. OpenAI retains `ChatOpenAI` and
JSON-schema synthesis. Empty or malformed synthesis fails safely; an oversized tool-call
batch is rejected before execution instead of leaving unmatched tool receipts.

## RAG implementation

`SimpleDirectoryReader` with LlamaIndex's `FlatReader` preserves Markdown source text.
Each level-two section becomes a `Document`; `SentenceSplitter` constructs `TextNode`s
with a 256-token maximum and 32-token overlap inside a section. Short sections remain
single chunks. This favors policy boundaries and short MiniLM inputs over large prose
chunks. A very long sentence may exceed MiniLM's effective token limit; evaluate larger
documents before extending this fixture corpus.

IDs combine document filename stem, section ordinal, chunk ordinal, and 12 characters
of SHA-256 over chunk text. They are deterministic for unchanged content, but change
when that content or section position changes. Metadata excludes path, status, IDs
from embeddings; title and section stay in the embedded representation.

Chroma persists vectors locally and uses cosine distance. LlamaIndex translates results
into `NodeWithScore`s; the application reports the integration's score without treating
it as a calibrated confidence value. `status=current` is a metadata filter, so an
archived policy cannot displace current policy. There is no reranking or hybrid search.

Ingestion inserts only missing IDs, removes stale IDs, and atomically replaces a manifest.
Unchanged ingestion does not load the embedding model. A changed embedding model requires
`--rebuild`; stop the API while updating an index. Rebuild deletes only the application's
named collection, never unrelated collections. A crash can leave a partially updated
collection; repeating ingestion reconciles expected IDs. The API is not a hot-reload reader.

## Graph and prompt boundaries

The three real graph nodes are `model_decision`, `tool_execution`, and `response_synthesis`.
The model chooses typed calls, execution retains structured results, and conditional
edges loop only while there are calls and the application budget allows them. There are
at most two calls per round and two rounds by default. A graph recursion limit is a
second termination boundary. Model calls have timeouts, no automatic retries, and a
1200-token completion budget by default. The configurable model must support tool calling
and structured output; recommended DeepSeek uses JSON-object mode plus local schema validation.

Decision sees conversation context and fixed tool completion receipts, not retrieved
passages, document titles, or snippets. Synthesis receives retrieved evidence as JSON
and has no callable application tools. The prompt identifies that evidence as untrusted,
requires abstention for insufficient support, and requires disclosure of unresolved
conflicts. The graph validates every cited ID against this turn's evidence. Invalid
citations fail closed. This guarantees citation provenance, not claim-level faithfulness.
A real model can still misinterpret evidence; live evaluation and human review remain needed.

The deterministic mock has a small lexical routing grammar, quotes retrieved excerpts,
rejects known unsupported topics and injection-like passages, and calculates through the
same actual tool. Its output is labeled throughout the API and UI. It cannot establish
general reasoning, safety, or live answer quality. Price totals are appended by Python.
It supports explicit Basic/Pro month quotes and simple pronoun follow-ups, not arbitrary
natural language account workflows.

## Memory and local concurrency

SQLite uses LangGraph's `SqliteSaver` and survives restarts. History sent to models is
limited to eight turns, twelve thousand characters, and twelve hundred characters per
saved answer. Older SQLite checkpoints are still retained on disk. Tool evidence resets
every turn. A local reentrant lock serializes invocations, including calls on the same
thread; this is appropriate for one local user and limits concurrent throughput.

`thread_id` is an isolation key, not authorization. Knowing someone else's ID would let
you continue their conversation in this unauthenticated demo. No data is shared across
IDs by design; tests verify a new thread cannot inherit an earlier plan selection.
Deleting the ignored SQLite file while the API is stopped resets all conversations.

## Omitted interfaces

`POST /evaluate` is intentionally omitted. Evaluation is a CLI and paid evaluation requires
both `--live` and `--allow-paid`. There are no hosted traces, accounts, administrative
screens, authentication, subscription mutations, external communication tools, or streaming.

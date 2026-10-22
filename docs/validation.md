# Executed local validation report

Date: 2026-10-14. Workspace: `/home/em/projects/ai-support-agent`.
Ubuntu-compatible Linux x86_64; Python 3.12.3; Node 24.11.0; npm 11.6.1; uv 0.13.0.
No real DeepSeek or OpenAI key was requested, inserted, or used. AI checks used mock mode with
actual local embeddings/retrieval/tools. This report describes local execution, not a
GitHub Actions run. Source and tests are linked from the root README.

Backend commands below ran from the repository root. The existing root `.venv` was
retained; a fresh checkout uses `uv run --project apps/api ...`. Frontend commands ran
inside `apps/web`. No build output, runtime index, conversation database, or credential
is intended for Git tracking.

| Exact command / operation | Final status | Observed evidence |
|---|---|---|
| `git init -b main` | PASS | New local repository; empty sandbox-protected `.git` required permission |
| `.venv/bin/uv lock --project apps/api` | PASS with dependency warnings | 178 resolved packages, including `langchain-deepseek==1.1.1`; tracked lock |
| `VIRTUAL_ENV=/home/em/projects/ai-support-agent/.venv .venv/bin/uv sync --project apps/api --active --locked --inexact` | PASS | Installed locked project dependencies while retaining unrelated pre-existing packages |
| `.venv/bin/uv lock --project apps/api --check --offline` | PASS | Project metadata agrees with lock; host cache access required permission |
| `npm ci --no-audit --no-fund` | PASS with dependency warning | Reproducible install from the npm lockfile |
| `PYTHONPATH=apps/api/src .venv/bin/python scripts/render_pricing.py` | PASS | Generated canonical price prose; consistency tests pass |
| `.venv/bin/support-ingest --rebuild` | PASS | 12 documents, 32 chunks, 32 added |
| `.venv/bin/support-ingest` | PASS | Same fingerprint; added 0, removed 0 |
| `.venv/bin/ruff check apps/api scripts` | PASS | No project-owned lint errors/warnings |
| `.venv/bin/ruff format --check apps/api scripts` | PASS | Owned Python files formatted |
| `.venv/bin/mypy --config-file apps/api/pyproject.toml apps/api/src` | PASS | 19 source files checked |
| `.venv/bin/python -m compileall -q apps/api/src` | PASS | Python package compiles/imports |
| `LANGGRAPH_STRICT_MSGPACK=true .venv/bin/pytest apps/api/tests -q` | PASS | 64 tests; strict checkpoint allowlist, provider wire contracts, tracing rejection |
| `AI_PROVIDER=mock .venv/bin/uvicorn ai_support_agent.main:app --host 127.0.0.1 --port 8000` | PASS | Lifespan initializes actual local retrieval; host loopback server starts |
| `curl --max-time 15 -sS http://127.0.0.1:8000/health` | PASS | `ok`, `mock`, `index_ready=true`, `inference_ready=true`, fictional disclosure |
| `POST /chat` through FastAPI TestClient and Chromium | PASS | Actual citations, both tools, USD 87.00 quote, isolated new conversation |
| `npm run lint` | PASS | Explicit ESLint check; no project-owned warnings |
| `npm run typecheck` | PASS | Explicit `tsc --noEmit` |
| `npm test` | PASS | 8 component tests, including DeepSeek labels; 1 test file |
| `npm run build` | PASS | Optimized production Next.js App Router build; separate lint/type checks also passed |
| `env -u NO_COLOR PLAYWRIGHT_BROWSERS_PATH=/home/em/projects/ai-support-agent/.cache/playwright npm run test:e2e` | PASS | 2 browser tests, desktop and mobile; real API; actual screenshots |
| `.venv/bin/support-evaluate` | PASS | 53 measured cases; JSON/CSV with actual retrieval and mock behavior metrics |
| `MPLCONFIGDIR=/tmp/fern-mpl .venv/bin/python scripts/plot_evaluation.py` | PASS | Actual PNG plotted from the saved JSON |
| `git diff --check` | PASS | Complete new-source diff, enabled by intent-to-add; no whitespace errors |
| `.venv/bin/python scripts/check_repository.py` | PASS | Relative links, required artifacts, secret-shaped values; no credential contents printed |
| Temporary Mermaid parser over README code blocks | PASS | Four actual diagrams parsed; no runtime project dependency added |
| Optional live DeepSeek/OpenAI smoke/evaluation | NOT RUN | No locally supplied key or authorization to spend inference credits |
| Hosted GitHub Actions | NOT RUN | No remote repository or push configured |
| Fresh Ubuntu OS / Node bootstrap installation | NOT RUN | Existing compatible toolchain retained; no system package replacement |

## Repairs verified during implementation

- DeepSeek uses its official LangChain adapter, explicit non-thinking mode, JSON-object
  synthesis with local Pydantic validation, and provider-specific credentials. HTTP and
  frontend provider enums/labels and evaluation CLI metadata were synchronized.
- The first new provider transport test patched the SDK completion client but missed its
  separate root client for structured responses. Four dummy-credential requests reached
  DeepSeek and were rejected with HTTP 401; no real key or successful paid inference was
  involved. Both clients now point to the offline transport, and test guards block external
  requests from either HTTP backend. Corrected wire/invalid-JSON tests pass offline.

- LlamaIndex's default cache location attempted a write outside the sandbox. The loader
  now uses the standard Hugging Face hub cache explicitly and supports offline cached loads.
- Sentence splitting initially discarded metadata with `include_metadata=False`. The
  loader now attaches the complete section metadata explicitly to every returned text node.
  Real ID/title/section retrieval and idempotence checks passed afterward.
- Hidden runtime fixture paths were skipped by the reader. Explicit hidden-path loading
  permits the controlled `.runtime/evaluation` corpora; hostile/conflict runs passed.
- mypy found graph-input and node types that needed explicit annotations/type checks.
  The corrected owned package passed without suppressing the errors.
- Frontend lint found a raw home anchor and anonymous PostCSS export; these now use
  Next.js Link and a named configuration. ESM package configuration removed the Vite warning.
- Mock routing missed ordinary cancellation/subscription/upload forms; the visible grammar
  was extended. The final measured results retain the actual remaining retrieval miss.
- LangGraph warned about deserializing owned Pydantic state types. An explicit class
  allowlist fixes serialization; pickle fallback remains disabled.
- Visual inspection found initial auto-scroll cropping the empty-state heading. The UI
  now starts/resets at the top and only scrolls toward new messages. Production browser
  screenshots were refreshed after that change.

## Environment restrictions and remaining dependency warnings

Initial sandbox PyPI/npm requests failed DNS/registry access; permitted host execution
completed the free dependency downloads. The sandbox's network namespaces also isolated
servers between commands. Host-loopback API/browser checks succeeded with permission.
Turbopack's first sandbox build failed with `Operation not permitted` while binding its
internal PostCSS worker port; the permitted host build passed. An initial sandboxed HTTP
test run stalled and was interrupted; the host suite passed in full. These initial
failures are not claimed as successful runs.

**Remaining npm warning:** `eslint@9.39.5` is marked unsupported/deprecated upstream.
Next.js 16.4.0's bundled `eslint-plugin-import@2.32.0`, `eslint-plugin-jsx-a11y@6.10.2`
and `eslint-plugin-react@7.37.5` declare peer support through ESLint 9. Trying ESLint 10
produced invalid peers; the compatible version was restored. Lint execution passes.
No rules were disabled or project warnings hidden. Upgrade the bundled plugins together
once Next.js ships compatible declarations.

**Python resolver warnings:** `llama-index-embeddings-huggingface@0.8.0` requests
`huggingface-hub[inference]`, but locked hub 1.33.0 has no such extra. Local embedding
execution was tested successfully; hosted Hugging Face inference is unused. During
initial resolution uv also normalized dependency metadata strings `>=3.5.*` and
`>= '2.7'`. The resolver did not identify their originating package in normal output;
they are upstream metadata warnings, not project specifiers. The locked offline metadata
check passes. No claim of a warning-free dependency installation is made.

The browser runner initially inherited both `NO_COLOR` and `FORCE_COLOR`, causing Node
color warnings. The final command removes the conflicting `NO_COLOR` value instead of
suppressing warnings. A first Matplotlib run built its free local font cache.

## Publication status

The local repository is reviewable and has no configured remote. No GitHub account was
modified and no commit or push was performed. Review first-person README reflections,
license attribution, measured fixture limitations and remaining dependency warnings
before publishing. API-key configuration remains the final optional setup action.

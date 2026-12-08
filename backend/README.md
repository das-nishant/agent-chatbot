# AgentProject

**AgentProject** is a FastAPI-based **AI Knowledge Assistant & Search Backend** with a built-in web console, a SQLite-persisted Knowledge Base, optional live DuckDuckGo/Wikipedia web search, LangChain (`ChatOpenAI` / OpenAI-compatible providers) integration, Server-Sent Events (SSE) token streaming, rate limiting, and optional bearer-token authentication.

When an API key (OpenAI, Gemini OpenAI-compat, Groq, OpenRouter) or local Ollama endpoint is configured—either in `.env` or directly in the **LLM Settings** tab—the agent runs live completions and streaming via LangChain. When no live provider is configured, it synthesizes answers locally from your **Knowledge Base** and optional web search.

---

## Project Architecture

```text
agent-project/
├── frontend/                  # Web UI served at / (static assets at /static)
│   ├── index.html             # Chat, Knowledge Base, Search, LLM Settings, Interface, Telemetry
│   ├── styles.css
│   └── app.js
└── backend/
    ├── app/
    │   ├── main.py            # FastAPI entry point, lifespan, middleware, /health, UI mount
    │   ├── agent/             # Agent pipeline (graph, context, prompts, parser, fallback, SSE)
    │   ├── api/v1/            # REST endpoints (/search, /knowledge, /agent/*)
    │   ├── core/              # Settings, logging, AgentError, rate limiter, bearer auth
    │   ├── db/                # SQLAlchemy DeclarativeBase, engine, session, init_db
    │   ├── middleware/        # RequestID & HTTP timing/logging middleware
    │   ├── models/            # SQLAlchemy Chat, Usage, and KnowledgeDocument models
    │   ├── repository/        # SQLAlchemy-backed repositories
    │   ├── schemas/           # Pydantic v2 request/response contracts
    │   └── services/          # SearchService, LLMService, ResponseService
    ├── Dockerfile
    ├── docker-compose.yml
    └── tests/
        └── test_api.py        # End-to-end FastAPI TestClient suite
```

### Agent Pipeline (`app/agent/graph.py`)

```text
input ─▶ search (Knowledge Base + optional Web) ─▶ build_context ─▶ llm_or_fallback ─▶ parse_output ─▶ output
```

---

## Project Interface

### Web & Documentation Interfaces

| Path | Description |
| :--- | :--- |
| `GET /` | Interactive Web UI (Agent Chat, Knowledge Base, Search Playground, LLM Settings, Interface, History & Usage) |
| `GET /health` | Service health check and active LLM mode (`live` or `fallback`) |
| `GET /docs` | Interactive Swagger / OpenAPI documentation |

### REST API v1 (`/api/v1`)

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET` | `/api/v1/search?query=...&limit=5&include_web=false` | Query Knowledge Base and optional Wikipedia |
| `POST` | `/api/v1/search` | Search with JSON body `{"query": "...", "limit": 5, "include_web": false}` |
| `GET` | `/api/v1/knowledge` | List Knowledge Base documents |
| `POST` | `/api/v1/knowledge` | Add a Knowledge Base document |
| `DELETE` | `/api/v1/knowledge/{doc_id}` | Delete a Knowledge Base document |
| `POST` | `/api/v1/agent/chat` | Run the full agent pipeline and return a JSON response |
| `POST` | `/api/v1/agent/stream` | Stream real-time SSE events (`status`, `sources`, `token`, `done`) |
| `GET` | `/api/v1/agent/chats?session_id=default` | Retrieve persisted chat turns |
| `DELETE` | `/api/v1/agent/chats?session_id=default` | Clear persisted chat turns |
| `GET` | `/api/v1/agent/usage` | View request counts and mode breakdown |
| `DELETE` | `/api/v1/agent/usage` | Reset usage telemetry |
| `GET` | `/api/v1/agent/settings` | Inspect LLM provider settings |
| `POST` | `/api/v1/agent/settings` | Update API key, base URL, and model (saved to `.env`) |
| `POST` | `/api/v1/agent/settings/test` | Test the active LLM provider connection |
| `GET` | `/api/v1/agent/interface` | Machine-readable metadata for the app, graph, and endpoints |

---

## Running Locally

From `agent-project/backend`:

```bash
.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

Then open `http://127.0.0.1:8000` in your browser.

### Environment Variables

See `.env.example`:
- `APP_NAME` — Application title (default: `AgentProject`)
- `API_PREFIX` — API route prefix (default: `/api/v1`)
- `OPENAI_API_KEY` — Optional; enables live `langchain-openai` completions
- `OPENAI_BASE_URL` — Optional OpenAI-compatible endpoint (Gemini, Groq, OpenRouter, Ollama)
- `OPENAI_MODEL` — Model name when live mode is active (default: `gpt-4o-mini`)
- `DATABASE_URL` — SQLAlchemy connection string (default: `sqlite:///./agent_project.db`)
- `REDIS_URL` — Optional Redis URL for distributed rate limiting (falls back to in-memory when unset)
- `API_AUTH_TOKEN` — Optional bearer token required on `/api/v1/*` when set
- `RATE_LIMIT_PER_MINUTE` — Requests allowed per client IP per minute (default: `60`)

---

## Database Migrations & Seeding

From `agent-project/backend`:

```bash
# Tables are auto-created on startup via init_db().
# To run Alembic CLI migrations (if alembic is installed via `uv add alembic`):
# alembic upgrade head

# Seed default docs or ingest a local markdown/text file
.venv\Scripts\python.exe -m scripts.seed_knowledge --file README.md
```

---

## Running Tests

From `agent-project/backend`:

```bash
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

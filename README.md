# BlogCraft AI — Professional AI Blog Writing Agent

BlogCraft AI is a production-ready, full-stack SaaS platform that transforms user topics, audience goals, SEO keywords, and optional reference documents into polished, long-form, SEO-optimized blog posts using an **8-agent Python pipeline powered by Groq LLMs**.

---

## 1. Project Overview

Most "AI blog writers" stuff a prompt and a reference PDF into a single completion call—resulting in truncation, repetitive filler, fabricated citations, and lost progress whenever an API request fails.

BlogCraft AI solves those problems with:

- **Stateful 8-agent orchestration** persisted in PostgreSQL
- **Dynamic context-window budgeting** backed by a configurable Groq model registry
- **Hierarchical Map-Reduce summarization** for large uploaded documents
- **Section-by-section drafting with rolling summaries** (resumable from the last completed section)
- **Human-in-the-loop outline approval** before full article writing begins
- **Targeted quality revision loops** bounded by a configurable retry limit
- **Full SaaS frontend** (auth, dashboard, workspace, live progress, split Markdown editor, AI rewrite tools, SEO/quality inspector, exports, settings)

---

## 2. Architecture

```text
React + TypeScript + Vite (Vercel)
        │  HTTPS / REST + JWT
        ▼
FastAPI Backend (Render Web Service)
  ├── Auth (Argon2id + PyJWT Access/Refresh)
  ├── Blog CRUD, Upload Validation, Export (MD / Sanitized HTML)
  ├── Stateful Pipeline Orchestrator
  │     ├── Agent 1: Topic Analyzer          -> ContentBrief
  │     ├── Agent 2: Outline Generator       -> BlogOutline (saved for approval)
  │     ├── Agent 3: Research & Prep         -> Map-Reduce + optional web search
  │     ├── Agent 4: Section Writer          -> Rolling BlogContext, per-section save
  │     ├── Agent 5: Blog Combiner           -> Seam/transition-only polish
  │     ├── Agent 6: SEO Optimizer           -> Title, slug, meta, FAQ, labeled links
  │     ├── Agent 7: Quality Reviewer        -> QualityReport + targeted revisions
  │     └── Agent 8: Final Output Generator  -> Final Markdown + BlogVersion snapshot
  └── TokenBudgetManager + GroqLLMService (ModelRegistry, retries, overflow recovery)
        │
        ├── PostgreSQL (Render Postgres — users, projects, sections, research, versions, tasks)
        └── Optional Worker Service (db_worker / Redis RQ) for long-running jobs
```

### Context-Window Management

Before every Groq request, `TokenBudgetManager` computes:

```text
available_input_tokens =
    model.max_context_tokens
  - reserved_output_tokens
  - system_prompt_tokens
  - safety_margin
```

- Uses `tiktoken` (`cl100k_base` / `o200k_base`) with a conservative `+12%` multiplier for non-OpenAI tokenizers and a deterministic fallback estimator.
- **Map-Reduce research summarization** chunks large PDFs/DOCX/MD/TXT files along heading and paragraph boundaries and summarizes hierarchically while preserving source attribution.
- **Rolling `BlogContext`** passes compact summaries of completed sections instead of the entire prior article.
- **Seam-level combining** polishes only transitions between adjacent sections so long articles are never silently truncated and code blocks/tables remain intact.
- **Automatic overflow recovery** shrinks context cleanly on overflow errors and applies bounded exponential backoff on 429/timeout/5xx errors.

### Resumable Generation

Every stage log and completed `BlogSection` is committed immediately to PostgreSQL. If a task fails or is cancelled:

- Already-completed sections stay intact.
- Clicking **Resume from Last Section** (or calling `POST /api/blogs/{blog_id}/resume-generation`) skips completed sections, rebuilds rolling context from their stored summaries, and continues seamlessly.

---

## 3. Features

- **User Auth**: Registration, login, JWT access + refresh rotation, logout, password strength validation, protected routes.
- **Dashboard**: KPI overview, search, status filter, pagination, delete confirmation modal.
- **Blog Creation Workspace**: Topic, audience, purpose, tone, category, complexity, target word count, keywords, special instructions, FAQ toggle, optional web research toggle, multi-file upload (`.txt`, `.md`, `.pdf`, `.docx`).
- **Interactive Outline Approval**: Edit title/slug/meta description, reorder/add/delete sections, tune per-section target word counts, edit FAQ questions before writing begins.
- **Live Generation Progress**: Honest stage-derived progress bar, section checkpoint cards, activity log, token usage & model telemetry, cancel & resume controls.
- **Blog Editor**: Editable title, split Markdown editor + sanitized preview (`remark-gfm` + `rehype-sanitize`), heading navigation, word count, SEO metadata panel & one-click re-optimize, quality report scorecard, version history, copy Markdown, download Markdown with frontmatter, export sanitized standalone HTML, regenerate single section, inline AI rewrite (`improve`, `change_tone`, `expand`, `shorten`, `add_example`, `fix_grammar`).
- **Settings**: Profile display, permitted Groq model selector (showing verified context/output specs), default writing preferences.

---

## 4. Technology Stack

| Layer | Technology |
| --- | --- |
| Frontend | React 18, TypeScript, Vite, Tailwind CSS, React Router, Axios, React Hook Form, Zod, `react-markdown` + `rehype-sanitize` |
| Backend | Python 3.12+, FastAPI, Pydantic v2, SQLAlchemy 2.x, Alembic, PyJWT, Argon2id (`argon2-cffi`), Bleach, Groq Python SDK, `tiktoken`, `pypdf`, `python-docx` |
| Database | PostgreSQL 16 (production / Docker) · SQLite supported for quick local tests |
| Workers | Inline (`BackgroundTasks`), Dedicated PostgreSQL Worker (`app.workers.db_worker`), or optional Redis RQ (`app.workers.rq_worker`) |
| Deployment | Vercel (Frontend), Render (Backend Web + Worker + PostgreSQL) |

---

## 5. Project Structure

```text
blogcraft-ai/
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   │   ├── blog/       # MarkdownPreview, OutlineEditor
│   │   │   ├── layout/     # Navbar, Footer, ProtectedRoute
│   │   │   └── ui/         # Button, Input, Textarea, Select, Card, Badge, Modal, Spinner
│   │   ├── contexts/       # AuthContext, ToastContext
│   │   ├── pages/          # Landing, Login, Register, Dashboard, CreateBlog, Progress, Editor, Settings
│   │   ├── services/       # Typed Axios API client with single-flight JWT refresh
│   │   ├── types/          # Shared TypeScript interfaces
│   │   ├── utils/          # Zod validation schemas & helpers
│   │   ├── App.tsx
│   │   └── main.tsx
│   ├── package.json
│   ├── vite.config.ts
│   ├── tailwind.config.js
│   └── vercel.json
├── backend/
│   ├── app/
│   │   ├── agents/         # 8 specialized agents
│   │   ├── api/            # auth, blogs, generation, editing, export, settings, deps
│   │   ├── core/           # config, security, logging, rate_limit, exceptions
│   │   ├── db/             # SQLAlchemy engine, Base, session
│   │   ├── models/         # ORM models
│   │   ├── orchestration/  # Stateful resumable pipeline orchestrator
│   │   ├── prompts/        # Prompt templates with injection defenses
│   │   ├── schemas/        # Pydantic v2 API & agent schemas
│   │   ├── services/       # GroqLLMService, ModelRegistry, TokenBudgetManager, DocumentProcessor, WebSearch
│   │   ├── utils/          # Slugify, reading time, safe HTML renderer, injection filter
│   │   ├── workers/        # executor, db_worker, rq_worker
│   │   └── main.py
│   ├── alembic/            # Alembic environment + initial migration 0001_initial.py
│   ├── tests/              # Pytest unit/API/pipeline suite + optional live Groq integration test
│   ├── requirements.txt
│   ├── pyproject.toml
│   └── Dockerfile
├── docker-compose.yml
├── render.yaml
├── .env.example
└── README.md
```

---

## 6. Local Installation

### Prerequisites

- Python **3.12+**
- Node.js **20+** and `npm` (for frontend dev/build — download from https://nodejs.org)
- PostgreSQL **16+** (or Docker Desktop to run `docker-compose.yml`), *or* SQLite for quick single-machine testing
- A Groq API key from https://console.groq.com/keys

---

## 7. Virtual Environment Setup

### Windows (PowerShell)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### Linux / macOS

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

---

## 8. Environment Variable Setup

Copy `.env.example` to `.env` at the repo root (and `frontend/.env.example` to `frontend/.env` for frontend):

**Windows (PowerShell):**

```powershell
Copy-Item .env.example .env
Copy-Item frontend\.env.example frontend\.env
```

**Linux / macOS:**

```bash
cp .env.example .env
cp frontend/.env.example frontend/.env
```

Generate a strong JWT secret:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

### Required vs Optional Variables

| Variable | Required? | Description |
| --- | --- | --- |
| `DATABASE_URL` | Required | SQLAlchemy URL (`postgresql+psycopg://...` or `sqlite:///./blogcraft.db`). Render `postgres://` URLs are auto-normalized. |
| `JWT_SECRET_KEY` | Required | Strong secret (>= 32 chars) for signing JWT access/refresh tokens. |
| `GROQ_API_KEY` | Required for live AI | Server-only Groq API key (never exposed to frontend). |
| `GROQ_MODEL` | Optional | Default Groq model ID (default: `llama-3.3-70b-versatile`). |
| `GROQ_MAX_CONTEXT_TOKENS` | Optional | Override default model max context (`0` = use registry default). |
| `GROQ_MAX_OUTPUT_TOKENS` | Optional | Override default model max output (`0` = use registry default). |
| `GROQ_TEMPERATURE` | Optional | Default temperature (default: `0.6`). |
| `GROQ_TIMEOUT_SECONDS` | Optional | Request timeout in seconds (default: `90`). |
| `CORS_ORIGINS` | Required in prod | Comma-separated allowed frontend origins. |
| `FRONTEND_URL` | Optional | Public URL of deployed Vercel frontend. |
| `GENERATION_EXECUTOR` | Optional | `inline` (default), `worker` (dedicated Postgres worker), or `rq` (Redis RQ). |
| `REDIS_URL` | Optional | Required only when `GENERATION_EXECUTOR=rq`. |
| `SEARCH_PROVIDER` / `SEARCH_API_KEY` | Optional | `none` (default), `tavily`, or `serper` for grounded external research. |
| `QUALITY_SCORE_THRESHOLD` | Optional | Minimum score (0–100) before targeted section revisions run (default: `75`). |
| `MAX_REVISION_ATTEMPTS` | Optional | Maximum automated revision rounds (default: `2`). |
| `VITE_API_BASE_URL` | Frontend | Backend base URL (e.g., `http://localhost:8000` locally or your Render URL in production). |

---

## 9. Database Setup

### Option A: Docker Compose (Recommended for PostgreSQL)

```bash
docker compose up -d postgres
```

### Option B: Quick Local SQLite

Set in `.env`:

```env
DATABASE_URL=sqlite:///./blogcraft.db
```

---

## 10. Database Migrations (Alembic)

Run from inside `backend/` with your virtual environment active:

```bash
alembic upgrade head
```

To generate a new migration after model changes:

```bash
alembic revision --autogenerate -m "describe your change"
alembic upgrade head
```

---

## 11. Backend Startup

From `backend/`:

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

- Health check: `http://localhost:8000/health`
- Interactive Swagger docs: `http://localhost:8000/docs`

---

## 12. Frontend Startup

From `frontend/`:

```bash
npm install
npm run dev
```

Open `http://localhost:5173`. Vite proxies `/api` and `/health` to `http://localhost:8000` automatically during local development.

---

## 13. Groq Configuration

Default models configured in `backend/app/services/model_registry.py` (never hardcoded inside agents):

- `llama-3.3-70b-versatile` — 131,072 context / 32,768 max output (recommended default)
- `llama-3.1-8b-instant` — 131,072 context / 8,192 capped output (fast drafts & summaries)
- `openai/gpt-oss-120b` — 131,072 context / 32,768 max output
- `openai/gpt-oss-20b` — 131,072 context / 16,384 max output

If you specify a custom or newly released model via `GROQ_MODEL`, the registry applies conservative limits unless overridden with `GROQ_MAX_CONTEXT_TOKENS` and `GROQ_MAX_OUTPUT_TOKENS`.

---

## 14. Testing Instructions

### Automated Tests (Mocked Groq — Zero API Cost)

From `backend/`:

```bash
python -m pytest -m "not integration" -v
```

### Live Groq Integration Test (Manual)

**Windows (PowerShell):**

```powershell
$env:RUN_LIVE_GROQ_TESTS = "1"
$env:GROQ_API_KEY = "gsk_your_key"
python -m pytest -m integration -v
```

**Linux / macOS:**

```bash
RUN_LIVE_GROQ_TESTS=1 GROQ_API_KEY=gsk_your_key python -m pytest -m integration -v
```

---

## 15. Vercel Deployment (Frontend)

1. Push this repository to GitHub.
2. Import the repository in **Vercel** and set **Root Directory** to `frontend`.
3. Build settings (auto-detected):
   - Framework Preset: **Vite**
   - Build Command: `npm run build`
   - Output Directory: `dist`
4. Add environment variable:
   - `VITE_API_BASE_URL` = `https://your-render-backend.onrender.com`
5. Deploy! `frontend/vercel.json` handles SPA routing and security headers.

---

## 16. Render Deployment (Backend + PostgreSQL)

1. In **Render**, choose **New → Blueprint** and connect your repository.
2. `render.yaml` provisions:
   - `blogcraft-ai-api` (Docker web service with `/health` check and `alembic upgrade head` pre-deploy command)
   - `blogcraft-ai-db` (Managed PostgreSQL 16)
   - `blogcraft-ai-worker` (Dedicated background worker for `GENERATION_EXECUTOR=worker`)
3. Fill in the `sync: false` secrets in the Render dashboard:
   - `GROQ_API_KEY`
   - `FRONTEND_URL` (your Vercel URL)
   - `CORS_ORIGINS` (your Vercel URL)
   - Optional: `SEARCH_PROVIDER` + `SEARCH_API_KEY`

---

## 17. Background Worker Deployment

- **Development / Low traffic (`GENERATION_EXECUTOR=inline`)**: FastAPI `BackgroundTasks` runs the pipeline asynchronously after returning `200 OK` from `/start-generation`.
- **Production Recommended (`GENERATION_EXECUTOR=worker`)**: Run `python -m app.workers.db_worker` as a dedicated Render Worker service. It polls PostgreSQL using `FOR UPDATE SKIP LOCKED` with zero Redis dependency.
- **Optional Redis RQ (`GENERATION_EXECUTOR=rq`)**: Set `REDIS_URL` and run `python -m app.workers.rq_worker`.

---

## 18. Production Security Checklist

- [ ] Set a strong random `JWT_SECRET_KEY` (>= 32 chars).
- [ ] Set `ENVIRONMENT=production` (enables JSON logs and HSTS header).
- [ ] Restrict `CORS_ORIGINS` to your exact Vercel domain (never `*`).
- [ ] Confirm `GROQ_API_KEY` is set only on the backend/worker, never prefixed with `VITE_`.
- [ ] Use PostgreSQL (not SQLite) in production and run `alembic upgrade head`.
- [ ] Use `GENERATION_EXECUTOR=worker` for reliable long-running generations on multi-worker deployments.
- [ ] Keep file upload limits conservative (`MAX_UPLOAD_SIZE_MB=10`).

---

## 19. Common Errors & Solutions

| Error | Fix |
| --- | --- |
| `GROQ_API_KEY is not configured` (503) | Add a valid `GROQ_API_KEY` to `.env` or Render environment variables and restart the backend. |
| `CORS policy blocked` in browser | Add exact frontend origin (e.g., `http://localhost:5173` or Vercel URL, no trailing slash) to `CORS_ORIGINS`. |
| `psycopg` / DB connection error | Verify PostgreSQL is running (`docker compose up -d postgres`) or switch temporarily to `sqlite:///./blogcraft.db`. |
| `401 Unauthorized` after idle | Access tokens expire after 60 minutes; the frontend refreshes automatically using the refresh token. Re-login if the refresh token expired. |
| `npm` not recognized (Windows) | Install Node.js 20 LTS from https://nodejs.org and restart your terminal. |

---

## 20. Future Enhancements

- Server-Sent Events (SSE) / WebSocket push streaming in addition to polling
- Redis-backed distributed rate limiting for horizontally scaled web replicas
- Direct CMS publishing connectors (WordPress, Ghost, Hashnode, Dev.to)
- Team workspaces, shared brand voice libraries, and editorial approval comments
- Automated image/diagram prompt suggestions and cover image generation

# RAG Pipeline Evaluator — Developer Guide

This guide is a code-oriented companion to [architecture.md](architecture.md). It preserves the useful implementation map from the former root architecture guide, but reflects the routes, configuration, and workflows currently present in the repository.

## Repository map

```text
rag-pipeline-evaluator/
├── docker-compose.yml              # Backend + static frontend runtime
├── backend/
│   ├── Dockerfile                  # Python 3.12 / Uvicorn image
│   ├── requirements.txt            # Minimum-version Python dependencies
│   ├── .env.example                # Placeholder configuration only
│   ├── app/
│   │   ├── main.py                 # FastAPI app, lifespan, middleware
│   │   ├── api/                    # Route modules and aggregation
│   │   ├── config/settings.py      # Pydantic environment settings
│   │   ├── core/security.py        # bcrypt + JWT identity resolution
│   │   ├── database/               # MongoDB manager and repositories
│   │   ├── middleware/             # Request logging and rate limits
│   │   ├── schemas/                # Request/response models
│   │   ├── services/               # Evaluation, SMTP, local-RAG, export logic
│   │   ├── scripts/                # Optional external-RAG adapters
│   │   └── utils/                  # Input safety, BM25, cost tracking, helpers
│   └── tests/                      # SMTP/model/RAG-response regression tests
├── frontend/
│   ├── Dockerfile                  # Node build stage → Nginx runtime
│   ├── nginx.conf                  # SPA fallback and static caching
│   └── src/
│       ├── App.tsx                 # React routes
│       ├── components/AppShell.tsx # Authenticated workspace shell
│       ├── pages/                  # Page-level workflows
│       └── styles/, styling/       # Design system and legacy page styling
└── docs/                           # Reviewed project documentation
```

## Runtime modules

| Module | Key files | What it does |
|---|---|---|
| Application bootstrap | [`main.py`](../backend/app/main.py) | Sets up FastAPI, optional MongoDB connection during lifespan, CORS, `slowapi`, request logging, `/`, `/health`, and `/api/v1`. |
| Authentication | [`api/auth.py`](../backend/app/api/auth.py), [`auth_service.py`](../backend/app/services/auth_service.py) | Registration and reset OTP creation, MongoDB-backed OTP limits, bcrypt password handling, JWT issuance, SMTP delivery. |
| Generation evaluation | [`api/rag_evaluation.py`](../backend/app/api/rag_evaluation.py), [`generation_evaluation_service.py`](../backend/app/services/generation_evaluation_service.py) | Atomic claim decomposition, primary Gemini judging, optional Groq second opinion, and report persistence. |
| Retrieval evaluation | [`api/retrieval_evaluation.py`](../backend/app/api/retrieval_evaluation.py), [`retrieval_evaluation_service.py`](../backend/app/services/retrieval_evaluation_service.py) | Query reformulation, candidate-pool construction, relevance/noise judging, coverage warnings, and optional streaming benchmark. |
| Corpus retrieval | [`corpus_retriever.py`](../backend/app/utils/corpus_retriever.py) | Internal lightweight Okapi BM25 used only to find independent evaluation candidates from a supplied corpus. |
| External RAGs | [`local_rag_service.py`](../backend/app/services/local_rag_service.py), [`hybrid_rag_client.py`](../backend/app/scripts/hybrid_rag_client.py) | Calls APIs owned by the evaluated RAG systems. |
| Reports and exports | [`evaluation_reports.py`](../backend/app/api/evaluation_reports.py), [`export_service.py`](../backend/app/services/export_service.py) | Per-user report CRUD, bookmarks, filtering, CSV and PDF exports. |

## Frontend routes

[`frontend/src/App.tsx`](../frontend/src/App.tsx) defines the following routes.

| Route | Page | Notes |
|---|---|---|
| `/` | `Welcome` | Public landing page. |
| `/register`, `/login` | `Signup`, `Login` | Public authentication screens. |
| `/request-reset-password`, `/reset-password` | `RequestResetPassword`, `ResetPassword` | Password-reset UI; see the contract note below. |
| `/home` | `Home` | Dashboard, recent reports, registered RAG source overview. |
| `/generation-evaluation` | `GenerationEvaluation` | Direct claim-level generation evaluation. |
| `/retrieval-evaluation` | `RetrievalEvaluation` | Manual-context or registered-local-RAG retrieval evaluation. |
| `/test-evaluation` | `TestEvaluation` | Full workflow: local RAG retrieval, then RAG answer generation, then faithfulness evaluation. |
| `/my-reports`, `/account-settings` | `MyReports`, `AccountSettings` | Per-user report and account operations. |
| `/system-logs`, `/user-management` | `SystemLogs`, `UserManagement` | Admin functions. Backend authorization remains authoritative. |

The `ABTesting.tsx` component and `/api/v1/ab-test` backend routes exist, but the browser route is commented out in `App.tsx`; treat it as an implemented backend capability without an exposed current navigation route.

## API quick reference

All paths below are prefixed with `/api/v1` unless noted otherwise. Consult FastAPI's live `/docs` endpoint for schemas generated by the running revision.

### Authentication

| Method | Path | Current request/behaviour |
|---|---|---|
| `POST` | `/auth/register` | `{name, email, password}`; creates a pending registration and sends a verification OTP. |
| `POST` | `/auth/verify-otp` | `{email, otp}`; completes **registration** and returns a JWT-bearing `UserLoginResponse`. |
| `POST` | `/auth/resend-otp` | Resends a pending OTP. |
| `POST` | `/auth/login` | `{email, password}`; returns an access token and user metadata. |
| `POST` | `/auth/forgot-password` | `{email}`; creates a password-reset OTP when the account exists. |
| `POST` | `/auth/reset-password` | Backend schema requires `{email, otp, new_password}`. |
| `POST` | `/auth/change-password`, `/auth/delete-account` | Authenticated account operations. |

### Evaluation and RAG access

| Method | Path | Use |
|---|---|---|
| `POST` | `/rag/evaluate` | Claim-level faithfulness evaluation for `{query, context, llm_output, rubric?}`. |
| `POST` | `/rag/save` | Save a generation evaluation report. |
| `POST` | `/retrieval/evaluate-retrieval` | Standard pseudo-ground-truth retrieval evaluation. |
| `POST` | `/retrieval/generate-variations` | Return query variations produced by the retrieval service. |
| `POST` | `/retrieval/run-benchmark` | SSE streaming benchmark with optional ranking metrics; not used by the current React client. |
| `POST` | `/retrieval/get-local-rag-chunks`, `/retrieval/get-local-rag-answer` | Call `/retrieve` or `/query` on a registered local RAG. |
| `POST` | `/retrieval/get-hybrid-rag-chunks`, `/retrieval/get-hybrid-rag-answer` | Optional adapter to the separately running Hybrid RAG. |
| `POST` | `/retrieval/get-bioragent-answer` | Optional BioRAGent adapter. |
| `POST` | `/local-rag/add`, `GET /local-rag/list` | Register/list local RAG connection metadata. |
| `DELETE` | `/local-rag/{rag_id}` | Remove a registration. |
| `POST` | `/local-rag/{rag_id}/test` | Re-run health/retrieve connectivity checks. |

### Workspace data

| Area | Paths |
|---|---|
| Reports | `/reports/save`, `/reports/my-reports`, `/reports/report/{id}`, `/reports/bookmarked`, `/reports/stats`, bookmark and PDF/CSV export routes. |
| Rubrics | `/rubrics/templates`, `/rubrics/save`, `/rubrics/my-rubrics`, `/rubrics/{id}`. |
| Annotations | `/annotations/recalculate` and `/annotations/datasets/*`. |
| Administration | `/admin/system-logs/*` and `/admin/users*`, including user roles/statuses. |

## External RAG contract

A registered **local RAG** is not bundled into this project. The evaluator stores its name, description, port, health state, and timestamps in `local_rags`, then calls it through Docker-host addressing.

| Endpoint expected from the external RAG | Minimum behaviour expected by the evaluator |
|---|---|
| `GET /health` | Return JSON with `{"status": "ok"}`. |
| `POST /retrieve` | Accept `query`, `top_k`, and `alpha`; return `chunks`, each with at least `chunk` text. Scores can also be returned. |
| `POST /query` | Accept `query`, `top_k`, and `alpha`; return a non-empty `answer` and optionally `context_chunks`. |

If `/query` returns `error`, `detail`, a failed status, an empty answer, or an error-prefixed answer string, [`rag_response.py`](../backend/app/utils/rag_response.py) treats it as a source failure. It is not sent to the faithfulness judge.

The legacy Hybrid RAG and BioRAGent adapters are optional backend integrations. They are not services in `docker-compose.yml`, and the current source-selection UI only displays user-registered local sources (plus manual context for retrieval evaluation).

## Local development

### Direct backend development

`Settings` loads `backend/.env` when running from the backend directory. At minimum, direct execution needs `MONGO_URI`, `DATABASE_NAME`, `JWT_SECRET`, and `GEMINI_API_KEY`; SMTP settings are needed for usable registration/reset OTP delivery.

```bash
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Use [`backend/.env.example`](../backend/.env.example) only as a placeholder template. Keep real values out of Git. The example currently omits `DATABASE_NAME`, even though direct `Settings` construction requires it; add it to a private local `.env`.

### Frontend development

```bash
cd frontend
npm ci
npm run dev
```

The client reads `VITE_API_BASE` at build time. Its localhost development fallback targets `http://localhost:8000` only when served on Vite's common local ports (`5173` or `4173`).

### Docker Compose

Compose reads interpolation values from a **root** `.env`, not `backend/.env`.

```bash
# From the repository root, after creating a private .env
docker compose up --build
```

The frontend is served on `http://localhost:3000` and the API on `http://localhost:8000`. The Compose frontend build defaults `VITE_API_BASE` to `http://localhost:8000`.

For a host-running RAG API, use `host.docker.internal` from the backend container, for example `HYBRID_RAG_URL=http://host.docker.internal:8001`.

## Dependencies actually declared

| Layer | Declared implementation |
|---|---|
| Backend runtime | Python 3.12 Docker base, FastAPI `>=0.115.0`, Uvicorn `>=0.32.0`, Pydantic `>=2.10.0`, PyMongo `>=4.10.0`. |
| Evaluation providers | `google-generativeai>=0.8.0`; optional `groq>=0.12.0`. |
| Auth/infrastructure | `bcrypt`, `python-jose`, `slowapi`, `certifi`, `cryptography`, SMTP from Python's standard library. |
| Frontend | React `^19.1.1`, React Router `^7.9.4`, Vite `^7.1.7`, TypeScript `~5.9.3`, `pdfjs-dist`, and Framer Motion. |

`backend/requirements.txt` uses minimum-version constraints, not fully pinned versions. The earlier statement that backend dependencies are pinned is therefore inaccurate.

## Verification commands

```bash
cd frontend && npm run build
cd backend && pytest
docker compose config --quiet
```

Avoid printing a rendered Compose configuration in shared logs because it can interpolate secret values.

## Current implementation notes to reconcile

These are deliberately recorded rather than silently documented as working behaviour:

1. **Password-reset contract mismatch.** The reset UI submits OTP verification to `/auth/verify-otp` and expects `reset_token`; that route is implemented for registration and returns `UserLoginResponse`. The backend reset route instead expects `{email, otp, new_password}`. The reset flow should be reconciled before it is represented as verified end-to-end functionality.
2. **Rank metrics are workflow-specific.** NDCG, MRR, and Hit Rate are calculated in `/retrieval/run-benchmark` only when ranked `chunks_with_scores` are present. The standard `/evaluate-retrieval` service does not populate them.
3. **Cost estimates are approximate.** Pricing is a static lookup table. `gemini-3.5-flash-lite`, the generation default, is not currently listed there and therefore uses the fallback pricing entry.
4. **Duplicate Hybrid answer registration.** `retrieval_evaluation.py` contains two registrations for `POST /get-hybrid-rag-answer`. Consumers should treat the route as a maintenance item rather than rely on duplicate operation definitions.

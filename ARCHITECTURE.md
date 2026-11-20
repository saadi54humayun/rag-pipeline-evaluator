# RAG Pipeline Evaluator — Architecture Guide

> A beginner-friendly walkthrough of the entire project, written so that a novice software engineer can understand how every piece fits together.

---

## Table of Contents

1. [What This Project Does](#1-what-this-project-does)
2. [High-Level Architecture](#2-high-level-architecture)
3. [Technology Stack](#3-technology-stack)
4. [Repository Structure](#4-repository-structure)
5. [Backend Deep Dive](#5-backend-deep-dive)
   - 5.1 [Entry Point & Application Setup](#51-entry-point--application-setup)
   - 5.2 [API Routing](#52-api-routing)
   - 5.3 [Authentication & Security](#53-authentication--security)
   - 5.4 [Database Layer](#54-database-layer)
   - 5.5 [Middleware](#55-middleware)
   - 5.6 [Schemas (Request/Response Models)](#56-schemas-requestresponse-models)
   - 5.7 [Core Evaluation Services](#57-core-evaluation-services)
   - 5.8 [External RAG Integrations](#58-external-rag-integrations)
   - 5.9 [Report Management & Export](#59-report-management--export)
6. [Frontend Deep Dive](#6-frontend-deep-dive)
   - 6.1 [Entry Point & Routing](#61-entry-point--routing)
   - 6.2 [Page-by-Page Breakdown](#62-page-by-page-breakdown)
7. [Data Flow: End-to-End Walkthrough](#7-data-flow-end-to-end-walkthrough)
   - 7.1 [Generation (Faithfulness) Evaluation](#71-generation-faithfulness-evaluation)
   - 7.2 [Retrieval Evaluation Benchmark](#72-retrieval-evaluation-benchmark)
   - 7.3 [Combined Test Evaluation](#73-combined-test-evaluation)
8. [Deployment & Infrastructure](#8-deployment--infrastructure)
9. [Key Metrics Explained](#9-key-metrics-explained)
10. [Environment Variables](#10-environment-variables)
11. [Glossary](#11-glossary)

---

## 1. What This Project Does

This is a **RAG (Retrieval-Augmented Generation) Pipeline Evaluator** — a web application that lets users measure how good a RAG system is.

A RAG system works in two phases:
1. **Retrieval** — Given a user question, retrieve relevant text chunks from a knowledge base.
2. **Generation** — Feed the question + retrieved chunks into a Large Language Model (LLM) to produce an answer.

Both phases can fail:
- The **retriever** might fetch irrelevant chunks (poor retrieval).
- The **generator** might ignore the chunks and hallucinate (poor faithfulness).

This evaluator measures both:

| What it evaluates | How it measures | Key metrics |
|---|---|---|
| **Generation quality** | LLM-as-a-judge classifies every sentence as faithful, inferred, extrapolated, or hallucinated | Faithfulness rate, Hallucination rate, Precision, Recall, F1, Context Sensitivity |
| **Retrieval quality** | Generates query variations → builds pseudo-ground truth → compares original retrieval against it | Recall@K, Precision@K, NDCG@K, MRR, Hit Rate, Context Sensitivity |

---

## 2. High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                         USER (Browser)                          │
└──────────────────────────────┬──────────────────────────────────┘
                               │  HTTP (REST API calls)
                               ▼
┌─────────────────────────────────────────────────────────────────┐
│                    FRONTEND (React + Vite)                       │
│  • Welcome / Login / Signup pages                                │
│  • Dashboard (Home)                                              │
│  • Generation Evaluation page                                    │
│  • Retrieval Evaluation page                                     │
│  • Test Evaluation page (combined)                               │
│  • My Reports, Account Settings, System Logs, User Management    │
│                                                                  │
│  Served via Nginx (production) or Vite dev server (development)  │
└──────────────────────────────┬──────────────────────────────────┘
                               │  HTTP requests to /api/v1/*
                               ▼
┌─────────────────────────────────────────────────────────────────┐
│                 BACKEND (Python / FastAPI)                        │
│                                                                  │
│  ┌─────────────┐  ┌──────────────────┐  ┌────────────────────┐  │
│  │  API Routes  │  │   Services       │  │   Database Layer   │  │
│  │  (routers)   │→ │  (business logic)│→ │  (MongoDB repos)   │  │
│  └─────────────┘  └──────────────────┘  └────────────────────┘  │
│         │                  │                                     │
│         │                  ▼                                     │
│         │         ┌──────────────────┐                          │
│         │         │  Google Gemini   │  (LLM-as-a-Judge)        │
│         │         │  API             │                          │
│         │         └──────────────────┘                          │
│         │                  │                                     │
│         │                  ▼                                     │
│         │         ┌──────────────────┐                          │
│         │         │  External RAG    │                          │
│         │         │  Systems         │                          │
│         │         │  • Hybrid RAG    │  (local, BM25 + dense)   │
│         │         │  • BioRAGent     │  (external, web scrape)  │
│         │         └──────────────────┘                          │
│         │                                                       │
│  ┌──────┴──────────────────────────────────────────┐            │
│  │  Middleware: Rate Limiter, Logging, CORS, Auth  │            │
│  └─────────────────────────────────────────────────┘            │
└──────────────────────────────┬──────────────────────────────────┘
                               │
                               ▼
                 ┌────────────────────────┐
                 │   MongoDB (Atlas or    │
                 │   local instance)      │
                 │                        │
                 │  Collections:          │
                 │  • users               │
                 │  • evaluation_reports  │
                 │  • system_logs         │
                 └────────────────────────┘
```

---

## 3. Technology Stack

| Layer | Technology | Purpose |
|---|---|---|
| **Frontend** | React 19 + TypeScript | UI components and pages |
| | Vite 7 | Build tool and dev server (fast HMR) |
| | React Router v7 | Client-side page routing |
| | Framer Motion | Animations (e.g. welcome page blur-in text) |
| | CSS (vanilla) | Styling (one CSS file per page) |
| **Backend** | Python 3.12 | Server language |
| | FastAPI | Web framework (async, auto-docs at `/docs`) |
| | Pydantic v2 | Request/response validation and serialization |
| | Uvicorn | ASGI server that runs the FastAPI app |
| **Database** | MongoDB | NoSQL document store for users, reports, logs |
| | PyMongo | Python driver for MongoDB |
| **AI/LLM** | Google Gemini API | LLM-as-a-judge for evaluation |
| | google-generativeai SDK | Python client for Gemini |
| **Auth** | JWT (python-jose) | Token-based authentication |
| | bcrypt | Password hashing |
| | Gmail SMTP | Email delivery for OTP verification |
| **DevOps** | Docker + Docker Compose | Containerized deployment |
| | Nginx | Static file server + reverse proxy for frontend |
| | SonarCloud | Code quality scanning |
| **Scraping** | Selenium + ChromeDriver | Screen-scraping BioRAGent web UI |

---

## 4. Repository Structure

```
RAG-Pipeline-Evaluator-Code/
│
├── docker-compose.yml          # Orchestrates backend + frontend containers
├── package.json                # Root-level dependencies (minimal)
├── sonar-project.properties    # SonarCloud config
│
├── backend/                    # Python FastAPI application
│   ├── Dockerfile              # Backend container definition
│   ├── requirements.txt        # Python dependencies (pinned)
│   ├── .env.example            # Template for environment variables
│   ├── make_admin.py           # CLI utility to promote a user to admin
│   ├── getAnswers.py           # Standalone script to test answer generation
│   ├── test_rag_evaluation.py  # Unit tests for RAG eval logic
│   ├── test_full_evaluation.py # Integration test for full eval workflow
│   │
│   ├── app/                    # Main application package
│   │   ├── main.py             # ★ FastAPI app creation, lifespan, middleware
│   │   ├── api/                # Route aggregation and auth endpoints
│   │   ├── config/             # Settings (env vars → Pydantic model)
│   │   ├── core/               # Security (JWT, bcrypt, OAuth2)
│   │   ├── database/           # MongoDB connection + repository classes
│   │   ├── middleware/         # Rate limiter, request logging
│   │   ├── models/             # Pydantic data models (User, Report, Log)
│   │   ├── routes/             # ★ All API endpoint definitions
│   │   ├── schemas/            # Request/Response Pydantic models
│   │   ├── scripts/            # Selenium scrapers + hybrid RAG client
│   │   ├── services/           # ★ Core business logic (evaluation!)
│   │   └── utils/              # Helpers, query validation
│   │
│   └── utils/                  # Standalone utilities (chunk inspection)
│
└── frontend/                   # React + Vite application
    ├── Dockerfile              # Multi-stage build → Nginx
    ├── nginx.conf              # Nginx config for SPA routing
    ├── package.json            # Node.js dependencies
    ├── vite.config.ts          # Vite configuration
    ├── index.html              # HTML entry point
    └── src/
        ├── main.tsx            # React DOM render
        ├── App.tsx             # ★ Route definitions
        ├── App.css / index.css # Global styles
        ├── pages/              # ★ One component per page
        ├── styling/            # One CSS file per page
        └── assets/             # Shared components (BlurText animation)
```

---

## 5. Backend Deep Dive

### 5.1 Entry Point & Application Setup

**File:** `backend/app/main.py`

This is where everything starts. When you run `uvicorn app.main:app`, Python executes this file.

```
1. setup_logging()           → Configure Python logging
2. FastAPI(lifespan=...)     → Create the app with startup/shutdown hooks
3. Startup hook              → Connect to MongoDB (non-fatal if it fails)
4. Add middleware             → Rate limiter, CORS, request logging
5. Include API router         → Mount all routes under /api/v1
6. Root & health endpoints    → GET / and GET /health
```

**Key concept — Lifespan:** FastAPI uses an `asynccontextmanager` to run code on startup (before the `yield`) and shutdown (after the `yield`). Here, startup connects to MongoDB and shutdown disconnects.

**Key concept — Middleware:** Code that runs on every request before/after the route handler. This app uses:
- `CORSMiddleware` — Allows the frontend (different port) to call backend APIs
- `LoggingMiddleware` — Records every API call to the `system_logs` MongoDB collection
- `RateLimiter` (slowapi) — Prevents abuse by limiting requests per IP per minute

### 5.2 API Routing

**File:** `backend/app/api/api.py`

This file is the "table of contents" for the entire API. It collects all route modules and mounts them under prefixes:

| Prefix | Module | Purpose |
|---|---|---|
| `/api/v1/auth` | `api/auth.py` | Register, login, OTP, password reset |
| `/api/v1/protected` | `api/protected.py` | Protected test endpoints |
| `/api/v1/rag` | `routes/rag_evaluation.py` | Generation (faithfulness) evaluation |
| `/api/v1/retrieval` | `routes/retrieval_evaluation.py` | Retrieval evaluation + benchmark + hybrid RAG |
| `/api/v1/reports` | `routes/evaluation_reports.py` | Save, view, search, export reports |
| `/api/v1/admin` | `routes/system_logs.py` | View system logs (admin only) |
| `/api/v1/admin` | `routes/user_management.py` | Manage users (admin only) |

### 5.3 Authentication & Security

**File:** `backend/app/core/security.py`

The app uses **JWT (JSON Web Token)** authentication:

```
     User                      Backend                    MongoDB
       │                          │                          │
       │  POST /auth/register     │                          │
       │  {name, email, password} │                          │
       │─────────────────────────→│                          │
       │                          │  Generate 6-digit OTP    │
       │                          │  Send via Gmail SMTP     │
       │  ← OTP email             │                          │
       │                          │                          │
       │  POST /auth/verify-otp   │                          │
       │  {email, otp}            │                          │
       │─────────────────────────→│                          │
       │                          │  bcrypt hash password    │
       │                          │  Insert user doc ───────→│
       │                          │  Create JWT token        │
       │  ← {token, user_id}     │                          │
       │                          │                          │
       │  (subsequent requests)   │                          │
       │  Authorization: Bearer <JWT>                        │
       │─────────────────────────→│                          │
       │                          │  Decode JWT → user_id    │
       │                          │  Attach to request       │
```

**How JWT works (simplified):**
1. When a user logs in, the server creates a JWT — a signed JSON blob containing `{user_id, email, role, expiry}`.
2. The frontend stores this JWT in `localStorage`.
3. Every subsequent request includes it in the `Authorization: Bearer <token>` header.
4. The backend decodes and verifies the JWT to identify the user.
5. Tokens expire after 30 minutes (configurable).

**Password security:** Passwords are hashed with bcrypt before storage. The original password is never stored.

**Roles:** Two roles exist:
- `developer` — Default. Can run evaluations and manage their own reports.
- `admin` — Can also view system logs and manage other users.

### 5.4 Database Layer

**File:** `backend/app/database/connection.py`

The backend uses **MongoDB** — a NoSQL document database where data is stored as JSON-like documents instead of rows in tables.

**DatabaseManager** is a singleton class that:
1. Connects to MongoDB on startup using PyMongo
2. Provides access to the database and collections
3. Uses `certifi` for SSL certificate verification (important for MongoDB Atlas cloud)

**Collections (think: "tables"):**

| Collection | Purpose | Key fields |
|---|---|---|
| `users` | User accounts | `_id`, `name`, `email`, `password_hash`, `role`, `status` |
| `evaluation_reports` | Saved evaluation results | `_id`, `user_id`, `report_name`, `query`, `context`, `llm_output`, `aggregate_metrics`, `sentence_evaluations`, `tags`, `is_bookmarked` |
| `system_logs` | API activity audit trail | `_id`, `timestamp`, `user_id`, `action`, `endpoint`, `status`, `duration_ms` |

**Repository Pattern:** Each collection has a dedicated repository class that encapsulates all database operations (CRUD). This keeps database logic separate from business logic:

| Repository | File | Operations |
|---|---|---|
| `UserRepository` | `database/repositories.py` | Create, find by email/ID, update, delete |
| `EvaluationReportRepository` | `database/evaluation_report_repository.py` | Save, retrieve, search/filter, bookmark, delete, export |
| `SystemLogRepository` | `database/system_log_repository.py` | Log actions, query with filters, get statistics |

### 5.5 Middleware

**Rate Limiter** (`middleware/rate_limiter.py`):
- Uses the `slowapi` library
- Global default: 1000 requests/minute/IP
- Specific endpoints have tighter limits (e.g. 30/minute for benchmark, 60/minute for login)
- Returns HTTP 429 ("Too Many Requests") when exceeded

**Logging Middleware** (`middleware/logging_middleware.py`):
- Intercepts every HTTP request
- Extracts: method, endpoint, IP, user agent, user identity from JWT
- Measures response time in milliseconds
- Saves a log entry to MongoDB's `system_logs` collection
- Classifies requests as SUCCESS, FAILURE, or WARNING based on HTTP status code

### 5.6 Schemas (Request/Response Models)

Pydantic schemas define the exact shape of data going in and out of the API. FastAPI uses these for:
- **Input validation** — Rejects malformed requests with helpful error messages
- **Output serialization** — Ensures responses are consistent JSON
- **API documentation** — Auto-generates OpenAPI spec at `/docs`

**Key schemas:**

| Schema | Fields | Used by |
|---|---|---|
| `RAGEvaluationRequest` | `query`, `context`, `llm_output` | POST /api/v1/rag/evaluate |
| `RAGEvaluationResponse` | `status`, `aggregate_metrics`, `sentence_evaluations` | ↑ response |
| `RetrievalEvaluationRequest` | `query`, `context`, `k`, `chunks_with_scores` | POST /api/v1/retrieval/evaluate-retrieval |
| `RetrievalEvaluationResponse` | `status`, `metrics`, `query_variations`, `ground_truth_collection` | ↑ response |
| `UserSignupRequest` | `name`, `email`, `password` | POST /api/v1/auth/register |
| `SaveReportRequest` | `report_name`, `query`, `context`, `llm_output`, `aggregate_metrics`, etc. | POST /api/v1/reports/save |

### 5.7 Core Evaluation Services

This is the heart of the project — where the actual RAG evaluation logic lives.

#### 5.7.1 Generation Evaluation (`services/generation_evaluation_service.py`)

**Purpose:** Evaluate how faithful an LLM-generated answer is to the retrieved context.

**Algorithm:**

```
Input: query, context, llm_output
                │
                ▼
   ┌─────────────────────────┐
   │  1. Split answer into   │
   │     sentences (regex)   │
   │     "A. B. C." → [A,B,C]│
   └────────────┬────────────┘
                │
                ▼
   ┌─────────────────────────┐
   │  2. Build judge prompt  │
   │     for Gemini          │
   │     (batched — one call │
   │      for ALL sentences) │
   └────────────┬────────────┘
                │
                ▼
   ┌─────────────────────────┐
   │  3. Call Gemini API     │
   │     (JSON output mode)  │
   │                         │
   │  For each sentence,     │
   │  classify as:           │
   │  • faithful             │
   │  • inferred             │
   │  • extrapolated         │
   │  • hallucinated         │
   │                         │
   │  + justification        │
   │  + supporting chunk     │
   └────────────┬────────────┘
                │
                ▼
   ┌─────────────────────────┐
   │  4. Compute aggregate   │
   │     metrics:            │
   │  • faithfulness_rate    │
   │  • hallucination_rate   │
   │  • inferred_rate        │
   │  • extrapolated_rate    │
   │  • precision            │
   │  • recall               │
   │  • f1_score             │
   └────────────┬────────────┘
                │
                ▼
   ┌─────────────────────────┐
   │  5. Score context       │
   │     sensitivity         │
   │  (separate LLM call)    │
   │  0.0 = generic answer   │
   │  1.0 = fully grounded   │
   └────────────┬────────────┘
                │
                ▼
   Output: sentence_evaluations + aggregate_metrics
```

**Four-tier classification system:**
- **Faithful** — Directly supported by the context
- **Inferred** — Logically follows from the context, even if not explicitly stated
- **Extrapolated** — Related to the topic but the information is NOT in the context
- **Hallucinated** — Contradicts the context or is completely made up

**Context Sensitivity** is an additional metric scored by a second LLM call: "How much does this answer depend on the retrieved context vs. the LLM's own knowledge?"

#### 5.7.2 Retrieval Evaluation (`services/retrieval_evaluation_service.py`)

**Purpose:** Evaluate how well the RAG retriever fetches relevant chunks for a query.

**Algorithm (Pseudo-Ground Truth approach):**

```
Input: query, context (chunks), k
                │
                ▼
   ┌─────────────────────────┐
   │  1. Parse context into  │
   │     individual chunks   │
   │     (split by newlines  │
   │    or "source:" markers)│
   └────────────┬────────────┘
                │
                ▼
   ┌─────────────────────────┐
   │  2. Generate 10-15      │
   │     query variations    │
   │     using Gemini        │
   │     (synonyms, rephrase,│
   │     technical vs simple)│
   └────────────┬────────────┘
                │
                ▼
   ┌─────────────────────────┐
   │  3. Build pseudo-ground │
   │     truth collection:   │
   │     • Take all available│
   │       chunks            │
   │     • LLM verifies each │
   │       chunk's relevance │
   │       (batched call)    │
   │     • Relevant chunks = │
   │       ground truth      │
   └────────────┬────────────┘
                │
                ▼
   ┌─────────────────────────┐
   │  4. Calculate metrics:  │
   │     • Recall@K          │
   │     • Precision@K       │
   │     • Hit Rate@K        │
   │     • NDCG@K            │
   │     (if scored chunks:) │
   │     • MRR               │
   │     • Context Sensitivity│
   └────────────┬────────────┘
                │
                ▼
   Output: metrics + ground_truth + chunk_analysis
```

**The `run-benchmark` endpoint** (`routes/retrieval_evaluation.py`) extends this with:
- Server-Sent Events (SSE) streaming for real-time progress updates
- Integration with external RAG systems (Hybrid RAG or BioRAGent)
- Per-variation retrieval metrics
- Automatic follow-up with generation evaluation

### 5.8 External RAG Integrations

The evaluator can connect to two different RAG systems to retrieve chunks and answers:

#### Hybrid RAG (`scripts/hybrid_rag_client.py`)

A **local** RAG API that you run alongside this project. It uses a hybrid retrieval approach:
- **BM25** — Traditional keyword-based search (good for exact term matches)
- **Dense retrieval** — Embedding-based semantic search (good for meaning)
- **Combined score** = α × dense + (1-α) × BM25 (α is configurable, default 0.6)

Endpoints consumed:
- `POST /retrieve` — Returns chunks with scores
- `POST /query` — Returns chunks + LLM-generated answer

#### BioRAGent (`scripts/bioragent_scrape.py`, `scripts/bioragent_answers.py`)

An **external** biomedical RAG system hosted at `bioragent.samyateia.de`. Since it doesn't have a public API, the evaluator uses **Selenium web scraping** to:
1. Open a headless Chrome browser
2. Navigate to the BioRAGent web UI
3. Type the query into the text input
4. Wait for results to load
5. Extract the chunks and/or answer from the page HTML

### 5.9 Report Management & Export

Users can save evaluation results as reports and manage them later.

**Save flow:**
1. User runs an evaluation on the frontend
2. Results are displayed
3. User clicks "Save Report" → enters a name, tags, and notes
4. Frontend sends `POST /api/v1/reports/save` with all data
5. Backend stores the entire evaluation (inputs + metrics + sentence evals) in MongoDB

**Query features:**
- **Search** — Full-text search across report name, query, and notes
- **Filter** — By date range, tags, faithfulness rate, hallucination rate
- **Pagination** — Skip/limit for large collections
- **Bookmarking** — Pin important reports to the dashboard

**Export formats:**
- **PDF** — Formatted report using ReportLab (includes metrics table, sentence evaluations, and chart-style breakdown)
- **CSV** — Spreadsheet-friendly format with separate sections for inputs, metrics, and evaluations

---

## 6. Frontend Deep Dive

### 6.1 Entry Point & Routing

**File:** `frontend/src/main.tsx` → `frontend/src/App.tsx`

The app starts in `main.tsx`, which renders the `<App>` component. `App.tsx` defines all client-side routes using React Router:

| Route | Component | Description |
|---|---|---|
| `/` | `Welcome` | Landing page with feature overview |
| `/register` | `Signup` | User registration form |
| `/login` | `Login` | User login form |
| `/home` | `Home` | Dashboard with pinned reports |
| `/generation-evaluation` | `GenerationEvaluation` | Run faithfulness evaluation |
| `/retrieval-evaluation` | `RetrievalEvaluation` | Run retrieval evaluation |
| `/test-evaluation` | `TestEvaluation` | Combined benchmark (retrieval + generation) |
| `/my-reports` | `MyReports` | View/search/export saved reports |
| `/account-settings` | `AccountSettings` | Change password, manage account |
| `/system-logs` | `SystemLogs` | Admin: view API activity logs |
| `/user-management` | `UserManagement` | Admin: manage users and roles |
| `/request-reset-password` | `RequestResetPassword` | Forgot password flow |
| `/reset-password` | `ResetPassword` | OTP-based password reset |

### 6.2 Page-by-Page Breakdown

#### Welcome Page (`Welcome.tsx`)
The public landing page. Uses the **BlurText** animation component to fade in the title and subtitle. Shows three feature cards (Synthetic Data, Quality Metrics, Debug & Optimize). Links to Register/Login.

#### Generation Evaluation Page (`GenerationEvaluation.tsx`)
The main evaluation interface:
1. **Input form** — Three text areas: Query, Context (retrieved chunks), LLM Output (the answer)
2. **File upload** — Optionally upload a `.txt` file containing the answer
3. **Submit** → Calls `POST /api/v1/rag/evaluate`
4. **Results display:**
   - Aggregate metrics (faithfulness rate, hallucination rate, precision, recall, F1)
   - Sentence-by-sentence breakdown with color-coded classifications
   - Each sentence shows its justification and supporting chunk from context
5. **Save** → Opens a modal for naming the report, adding tags and notes

#### Retrieval Evaluation Page (`RetrievalEvaluation.tsx`)
1. **Input form** — Query + Context (chunks separated by newlines) + K value
2. **Submit** → Calls `POST /api/v1/retrieval/evaluate-retrieval`
3. **Results:**
   - Recall@K and Precision@K metrics
   - Query variations generated
   - Ground truth collection (which chunks the LLM judged relevant)
   - Chunk-by-chunk analysis (relevant vs. not relevant)

#### Test Evaluation Page (`TestEvaluation.tsx`)
The most powerful page — runs the full end-to-end benchmark:
1. **Input:** Just a query + RAG source selection (Hybrid RAG or BioRAGent)
2. **RAG parameters:** Top-K, alpha (for hybrid weighting)
3. **Click "Run Benchmark"** → Backend streams progress via SSE
4. **Real-time log panel** shows each step (variations, retrieval, verification, scoring)
5. **Automatic generation evaluation** runs after retrieval completes
6. **Results display:**
   - Retrieval metrics (Recall@K, Precision@K, NDCG, MRR, Hit Rate, Context Sensitivity)
   - Per-variation metrics table (expandable to show retrieved chunks)
   - Retrieved context panel
   - Generation evaluation results (faithfulness metrics + sentence breakdown)

#### My Reports Page (`MyReports.tsx`)
- Lists all saved evaluation reports
- Search bar + advanced filters (date range, metric thresholds, tags)
- Click a report to expand full details
- Actions: Edit name/tags/notes, toggle bookmark, export PDF/CSV, delete
- Color-coded metric pills (green/yellow/red)

#### System Logs Page (`SystemLogs.tsx`)
Admin-only page showing all API activity:
- Filterable by action type, status, date range, user
- Searchable across usernames, actions, endpoints
- Statistics view (total requests, success/failure counts, top actions)
- Export to PDF/CSV

#### User Management Page (`UserManagement.tsx`)
Admin-only page for managing user accounts:
- List all users with search and filter
- Change user roles (developer ↔ admin)
- Update user status (active / suspended / inactive)
- Create new users
- Delete users

---

## 7. Data Flow: End-to-End Walkthrough

### 7.1 Generation (Faithfulness) Evaluation

```
User fills in query, context, and LLM output
        │
        ▼
Frontend: POST /api/v1/rag/evaluate
        │  Body: { query, context, llm_output }
        ▼
Backend route: rag_evaluation.py → evaluate_rag_response()
        │
        ▼
Service: generation_evaluation_service.evaluate_faithfulness()
        │
        ├─ Split llm_output into sentences using regex
        ├─ Build single prompt with ALL sentences + context
        ├─ Call Gemini API (JSON mode) → get per-sentence classification
        ├─ Count faithful / inferred / extrapolated / hallucinated
        ├─ Compute aggregate metrics (rates, precision, recall, F1)
        └─ Return structured result
        │
        ▼
Frontend receives response → displays metrics + sentence table
        │
        ▼
User optionally saves report → POST /api/v1/reports/save
        │
        ▼
Backend stores in MongoDB "evaluation_reports" collection
```

### 7.2 Retrieval Evaluation Benchmark

```
User enters query + selects RAG source (Hybrid)
        │
        ▼
Frontend: POST /api/v1/retrieval/get-hybrid-rag-chunks
        │  → Gets chunks with scores from local RAG API
        │
        ▼
Frontend: POST /api/v1/retrieval/run-benchmark (SSE stream)
        │  Body: { query, k, context, chunks_with_scores }
        │
        ▼
Backend benchmark stream:
        │
        ├─ Step 1: Generate query variations via Gemini
        │    "What is X?" → ["Explain X", "Tell me about X", ...]
        │
        ├─ Step 2: Retrieve chunks for each variation
        │    Uses provided context with heuristic keyword scoring
        │    (or scrapes BioRAGent if no context provided)
        │
        ├─ Step 3: Deduplicate + verify relevance
        │    heuristic_verify_chunk() — keyword overlap check
        │    Relevant chunks → ground truth collection
        │
        ├─ Step 4: Compute metrics
        │    Compare original query's top-K against ground truth
        │    Recall@K, Precision@K, NDCG@K, MRR, Hit Rate
        │
        ├─ Step 5: LLM context sensitivity judge
        │    Gemini scores how well chunks cover the query (0-1)
        │
        └─ Step 6: Stream final results to frontend
        │
        ▼
Frontend displays metrics, per-variation table, ground truth
```

### 7.3 Combined Test Evaluation

The Test Evaluation page chains both flows automatically:
1. Runs the retrieval benchmark (7.2 above)
2. When done, gets the LLM answer from the same RAG source
3. Runs the generation evaluation (7.1) with:
   - The original query
   - The retrieved context from step 1
   - The LLM answer from step 2
4. Displays both sets of metrics on the same page

---

## 8. Deployment & Infrastructure

### Docker Compose Setup

The `docker-compose.yml` defines two services:

**Backend container:**
- Base image: `python:3.12-slim`
- Installs dependencies from `requirements.txt`
- Runs: `uvicorn app.main:app --host 0.0.0.0 --port 8000`
- Exposed port: `8000`
- Health check: HTTP request to `/`

**Frontend container (multi-stage build):**
- **Stage 1 (builder):** `node:20-alpine` → `npm ci` + `npm run build` → produces static files
- **Stage 2 (production):** `nginx:alpine` → serves the built static files
- Exposed port: `80` (mapped to `3000` on host)
- Health check: HTTP request to `/`

**Networking:**
- Both containers share a `rag-network` Docker bridge network
- Frontend depends on backend (`depends_on`)
- `HYBRID_RAG_URL` defaults to `http://host.docker.internal:8001` (allows Docker containers to reach your Mac's localhost)

### Local Development

Without Docker:
```bash
# Backend
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# Frontend
cd frontend
npm install
npm run dev    # Vite dev server on port 5173
```

### MongoDB

The app supports:
- **MongoDB Atlas** (cloud) — Set `MONGO_URI=mongodb+srv://...` in `.env`
- **Local MongoDB** — Uncomment the `mongodb` service in `docker-compose.yml`
- **No MongoDB** — The app starts with a warning; auth and reports won't work, but evaluation endpoints still function

---

## 9. Key Metrics Explained

### Generation Metrics

| Metric | Formula | What it tells you |
|---|---|---|
| **Faithfulness Rate** | `faithful_count / total_sentences` | What fraction of sentences are directly supported by context |
| **Hallucination Rate** | `hallucinated_count / total_sentences` | What fraction of sentences contradict or are absent from context |
| **Inferred Rate** | `inferred_count / total_sentences` | What fraction are logically implied by context |
| **Extrapolated Rate** | `extrapolated_count / total_sentences` | What fraction add info not in context (but not contradicting) |
| **Precision** | `faithful_count / total_sentences` | Proportion of sentences that are strictly faithful |
| **Recall** | `(faithful + inferred) / total_sentences` | Proportion of sentences grounded in context (strict + inferred) |
| **F1 Score** | `2 × precision × recall / (precision + recall)` | Harmonic mean of precision and recall |
| **Context Sensitivity** | LLM judge score (0.0–1.0) | How dependent is the answer on the retrieved context |

### Retrieval Metrics

| Metric | Formula | What it tells you |
|---|---|---|
| **Recall@K** | `relevant_in_top_K / total_relevant` | What fraction of all relevant chunks made it into top-K |
| **Precision@K** | `relevant_in_top_K / K` | What fraction of top-K chunks are actually relevant |
| **Hit Rate@K** | `1 if any relevant in top-K, else 0` | Did the retriever find at least one relevant chunk? |
| **NDCG@K** | Discounted Cumulative Gain / Ideal DCG | Are relevant chunks ranked higher than irrelevant ones? |
| **MRR** | `1 / rank_of_first_relevant` | How quickly does the first relevant chunk appear? |
| **Context Sensitivity** | LLM judge score (0.0–1.0) | How well does the total retrieved context cover the query? |

---

## 10. Environment Variables

Create a `.env` file in `backend/` (see `.env.example`):

| Variable | Required | Description |
|---|---|---|
| `MONGO_URI` | Yes (for auth/reports) | MongoDB connection string |
| `DATABASE_NAME` | No | Database name (default: `rag_evaluator`) |
| `JWT_SECRET` | Yes | Secret key for signing JWT tokens — must be long and random |
| `GEMINI_API_KEY` | Yes | Google Gemini API key — powers all LLM evaluation |
| `GEMINI_MODEL_NAME` | No | Model to use (default: `gemini-pro`) |
| `SMTP_HOST` | For email | SMTP hostname (for Gmail: `smtp.gmail.com`) |
| `SMTP_PORT` | For email | SMTP-over-SSL port (`465`) |
| `SMTP_SECURE` | For email | Enable implicit TLS (`true`) |
| `SMTP_USER` | For email | Gmail address used to authenticate |
| `SMTP_PASS` | For email | Google App Password |
| `MAIL_FROM` | For email | Sender display name and email address |
| `HYBRID_RAG_URL` | For hybrid RAG | URL of local hybrid RAG API (default: `http://localhost:8001`) |
| `DEBUG` | No | Enable debug mode (default: `false`) |

Frontend uses:
| Variable | Description |
|---|---|
| `VITE_API_BASE` | Backend API URL (default: `http://localhost:8000`). Set at build time. |

---

## 11. Glossary

| Term | Definition |
|---|---|
| **RAG** | Retrieval-Augmented Generation — an architecture where an LLM is given relevant context retrieved from a knowledge base before generating an answer |
| **Chunk** | A piece of text from the knowledge base, typically a paragraph or section |
| **Faithfulness** | Whether the LLM's answer is supported by the retrieved context |
| **Hallucination** | When the LLM generates information not present in (or contradicting) the context |
| **LLM-as-a-Judge** | Using a Large Language Model to evaluate the output of another LLM |
| **Pseudo-Ground Truth** | A set of "correct" relevant chunks built automatically (via query variations and LLM verification) rather than by human annotators |
| **Top-K** | The K highest-ranked chunks returned by the retriever |
| **NDCG** | Normalized Discounted Cumulative Gain — a ranking metric that gives more credit to relevant results appearing earlier |
| **MRR** | Mean Reciprocal Rank — measures how early the first relevant result appears |
| **JWT** | JSON Web Token — a compact, signed token used for stateless authentication |
| **OTP** | One-Time Password — a 6-digit code sent via email for verification |
| **SSE** | Server-Sent Events — a protocol where the server pushes updates to the client over a single HTTP connection |
| **CORS** | Cross-Origin Resource Sharing — browser security mechanism that allows/restricts cross-domain API calls |
| **BM25** | Best Matching 25 — a classic keyword-based search ranking algorithm |
| **Dense Retrieval** | Using vector embeddings to find semantically similar text, even without keyword overlap |
| **Hybrid Retrieval** | Combining BM25 and dense retrieval with a weighted score |
| **Pydantic** | A Python library for data validation using type annotations |
| **FastAPI** | A modern Python web framework that auto-generates API docs and validates requests/responses |
| **Uvicorn** | An ASGI server that runs FastAPI applications |
| **Singleton** | A design pattern where only one instance of a class exists throughout the application |
| **Repository Pattern** | A design pattern that abstracts database operations behind a clean interface |

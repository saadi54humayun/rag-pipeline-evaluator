# RAG Pipeline Evaluator — Architecture

> This document describes the implementation in this repository. It is an **evaluation application**, not an implementation of the RAG systems it evaluates. See [evaluation-methodology.md](evaluation-methodology.md) for metric definitions and validity limits.

## Purpose and scope

RAG Pipeline Evaluator is a React/FastAPI application for inspecting two parts of a retrieval-augmented generation workflow:

- **Retrieval evaluation**: builds a verified, pseudo-ground-truth pool of text chunks and compares an evaluated top-*K* result against it.
- **Generation evaluation**: decomposes an answer into atomic claims and asks an LLM judge whether each claim is supported by supplied context.

The evaluator can accept manually supplied text or call separately running RAG APIs. Those external systems retrieve chunks and generate answers; the evaluator does not own their indexes, embeddings, documents, or answer-generation models.

## System context

```text
[Researcher] --> [React web client] --> [FastAPI evaluator]
                                             |
                                             +--> [MongoDB / MongoDB Atlas]
                                             +--> [Gemini API]
                                             +--> [Groq API, optional]
                                             +--> [SMTP provider]
                                             +--> [External RAG APIs]
```

## Component boundaries

| Boundary | Implementation | Responsibility |
|---|---|---|
| Web client | [`frontend/`](../frontend) | React 19 + TypeScript pages, API calls, report visualisation, local RAG configuration UI, and client-side routing. |
| Static delivery | [`frontend/Dockerfile`](../frontend/Dockerfile), [`frontend/nginx.conf`](../frontend/nginx.conf) | Builds the Vite bundle and serves it with Nginx. Nginx serves the SPA and static assets; it does **not** proxy API calls. |
| API application | [`backend/app/main.py`](../backend/app/main.py) | FastAPI lifespan, CORS, rate limiting, request logging, root/health routes, and the `/api/v1` router. |
| Evaluation services | [`backend/app/services/`](../backend/app/services) | Retrieval pseudo-ground-truth construction, generation faithfulness judging, custom-RAG access, OTP email delivery, report export, and built-in rubric definitions. |
| Persistence | [`backend/app/database/`](../backend/app/database) | PyMongo connection and repositories for users, reports, authentication state, local RAG registrations, logs, rubrics, and annotation datasets. |
| External integrations | [`backend/app/scripts/`](../backend/app/scripts), [`local_rag_service.py`](../backend/app/services/local_rag_service.py) | Calls optional external RAG systems and LLM/email providers. These integrations are adapters, not part of the evaluator's data plane. |

## API composition

[`backend/app/api/api.py`](../backend/app/api/api.py) mounts route modules below `/api/v1`:

| Prefix | Main responsibility |
|---|---|
| `/auth` | Registration OTPs, login, password operations, account deletion. |
| `/rag` | Generation/faithfulness evaluation and generation-report saving. |
| `/retrieval` | Retrieval evaluation, variation generation, streaming benchmark, and external-RAG adapter endpoints. |
| `/local-rag` | Registration, health testing, listing, and deletion of configured local RAG APIs. |
| `/reports` | Saving, searching, retrieving, updating, bookmarking, and exporting reports. |
| `/rubrics`, `/annotations` | Rubric templates/custom rubrics and human annotation datasets/recalculation. |
| `/admin` | System-log and user-management operations. |
| `/ab-test` | Backend A/B comparison API. The frontend page exists but its route is currently commented out in [`App.tsx`](../frontend/src/App.tsx). |

All evaluation and management routes that accept user data use FastAPI schemas. Most operational routes require `Authorization: Bearer <JWT>` through `get_current_user`.

## Evaluation data flows

### Retrieval

```text
[React client] --> [External RAG API] --> retrieved chunks and scores
      |
      +--> [FastAPI evaluator]
                |
                +--> [Gemini]          : reformulate query
                +--> [External RAG API]: collect variation candidates
                +--> [Independent corpus BM25]: collect independent candidates
                +--> [Gemini]          : verify relevance and noise
      |
      +<-- metrics, evidence, and coverage warnings
```

The regular frontend workflow uses `/evaluate-retrieval`. `/retrieval/run-benchmark` is a separate server-sent-events endpoint with extra streaming and ranking logic; it is implemented but is not called by the current React pages.

### Generation

```text
[React client] --> [External RAG API] --> answer and context
      |
      +--> [FastAPI evaluator]
                |
                +--> [Gemini]: decompose answer into claims
                +--> [Gemini]: judge claim support
                +--> [Groq, optional]: obtain a second judgment
      |
      +<-- claim evaluations, aggregate metrics, and cost estimate
```

The external-answer adapter rejects common error-shaped `/query` responses before they reach the faithfulness judge. A source failure is therefore a generation failure, not a hallucination score.

## Persistence model

MongoDB is accessed with PyMongo. `DatabaseManager` uses `certifi`'s CA bundle for its TLS connection. The evaluator persists application metadata and evaluation artefacts; it does not persist an external RAG's vector index or corpus unless that corpus is submitted as an evaluation input.

| Collection | Role |
|---|---|
| `users` | Accounts, password hashes, role/status, and login metadata. |
| `pending_auth` | OTPs and pending-registration data. A TTL index removes records after `expires_at`. |
| `evaluation_reports` | Generation, retrieval, and comparison reports, user metadata, bookmarks, and export source data. |
| `system_logs` | Request middleware audit entries and aggregate statistics source. |
| `local_rags` | Registered external local-RAG connection metadata (name, port, health status, timestamps). |
| `evaluation_rubrics` | User-defined rubric categories. |
| `annotation_datasets` | Saved human relevance annotations. |

## Runtime and deployment

[`docker-compose.yml`](../docker-compose.yml) defines two services on `rag-network`:

| Service | Container port → host port | Notes |
|---|---|---|
| `backend` | `8000 → 8000` | Python 3.12 slim image, Uvicorn, FastAPI health check. |
| `frontend` | `80 → 3000` | Node 20 build stage and Nginx static runtime. `VITE_API_BASE` is a **build argument**. |

MongoDB Atlas, Gmail SMTP, Gemini, Groq, and any RAG API are external to this Compose stack. The optional, commented-out MongoDB Compose service is not active by default.

For an evaluator container to reach a RAG API running on the Docker host, Compose defaults `HYBRID_RAG_URL` to `http://host.docker.internal:8001`. Configured local RAGs are likewise registered as `http://host.docker.internal:<port>` after a health check. This is a local-Docker convention, not a portable production discovery mechanism.

## Configuration and providers

The Pydantic settings class is in [`backend/app/config/settings.py`](../backend/app/config/settings.py). In Compose, values are interpolated from the **repository-root** `.env` and explicitly passed to the backend container; `backend/.env` is not automatically injected by Compose.

| Concern | Current configuration / default |
|---|---|
| Retrieval LLM | `GEMINI_MODEL_NAME`, default `gemini-2.5-flash`. Used for query variations and chunk verification. |
| Generation primary judge | `GENERATION_GEMINI_MODEL_NAME`, default `gemini-3.5-flash-lite`. Used for atomic-claim decomposition and primary judging. |
| Generation secondary judge | Optional `GROQ_API_KEY`; `GROQ_MODEL_NAME` defaults to `llama-3.3-70b-versatile`. |
| Email | `SMTP_HOST`, `SMTP_PORT=465`, `SMTP_SECURE=true`, `SMTP_USER`, `SMTP_PASS`, and `MAIL_FROM`. The implementation uses `smtplib.SMTP_SSL` with `ssl.create_default_context()`. |
| Database | Required `MONGO_URI` and `DATABASE_NAME` in settings. Compose supplies `DATABASE_NAME` with a `rag_evaluator` fallback. |
| Auth | `JWT_SECRET`, `JWT_ALGORITHM` (default `HS256`), and `ACCESS_TOKEN_EXPIRE_MINUTES`. Settings default to 30 minutes; Compose supplies 60 minutes unless overridden. |

`OPENAI_API_KEY` and `OPENAI_MODEL_NAME` remain fields in settings, but the audited evaluation services do not use OpenAI. They should not be presented as an active evaluation-provider integration.

## Design decisions and boundaries

1. **Evaluator/RAG separation** — a registered RAG must expose its own `/health`, `/retrieve`, and `/query` endpoints. The evaluator records only connection metadata and submitted results.
2. **Independent evidence path** — a supplied corpus is chunked and searched by an internal BM25 implementation before LLM verification. This reduces, but does not remove, the circularity of evaluating a retriever only with its own results.
3. **Claim-level generation analysis** — the response field is historically named `sentence_evaluations`, but its preferred unit is an atomic claim. See the methodology for fallbacks and implications.
4. **Provider degradation** — Groq is optional. Generation still returns Gemini-primary results if the secondary judge fails. Retrieval's verification fallback assumes chunks are relevant, which is intentionally documented as a bias rather than evidence of relevance.
5. **Server-side authorization** — JWT identity is verified and then resolved to the current MongoDB user record, so changed status/role is applied on the next authenticated backend request. Client-side route visibility is not an authorization boundary.

## Deliberately not claimed

This repository does **not** establish a human-labeled benchmark, a calibrated clinical/legal metric, a guarantee that the external RAG's score fields are comparable, or a production-grade multi-tenant RAG hosting system. It provides an inspectable evaluation workflow whose results need methodological interpretation.

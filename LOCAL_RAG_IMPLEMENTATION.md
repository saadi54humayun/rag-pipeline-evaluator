# Custom Local RAG Testing Feature - Implementation Guide

## Overview

You can now test custom, locally running RAGs directly from the Test Evaluation page. This feature allows users to connect their own RAG APIs and evaluate them alongside the built-in Hybrid RAG and BioRAGent systems.

## Architecture

### Backend Components

#### 1. Local RAG Service (`backend/app/services/local_rag_service.py`)
- **Purpose**: Manages all interactions with custom local RAG APIs
- **Key Features**:
  - Add/list/delete local RAG configurations
  - Health checks and connectivity testing
  - Retrieve chunks from local RAGs
  - Get answers from local RAGs
  - Scrape results for multiple queries

**Key Methods**:
- `add_local_rag(name, port, description)` - Register a new local RAG
- `get_local_rag_chunks(rag_id, query, top_k, alpha)` - Retrieve context chunks
- `get_local_rag_answer(rag_id, query, top_k, alpha)` - Get LLM answers
- `scrape_local_rag_queries(rag_id, queries, top_k, alpha)` - Batch retrieval for benchmark

#### 2. Local RAG Routes (`backend/app/routes/local_rag.py`)
- **Purpose**: RESTful API endpoints for managing local RAG configurations
- **Endpoints**:
  - `POST /local-rag/add` - Add a new local RAG
  - `GET /local-rag/list` - List all registered local RAGs
  - `DELETE /local-rag/{rag_id}` - Delete a local RAG
  - `POST /local-rag/{rag_id}/test` - Test RAG connectivity
  - `GET /local-rag/{rag_id}/config` - Get RAG configuration

#### 3. Retrieval Evaluation Updates (`backend/app/routes/retrieval_evaluation.py`)
- **Changes**:
  - Added `LocalRAGRequest` Pydantic model
  - `GET /retrieval/get-local-rag-chunks` - Retrieve chunks from local RAG
  - `GET /retrieval/get-local-rag-answer` - Get answer from local RAG
  - Updated `run_benchmark` to support local RAG as `rag_source`
  - Pre-fetch chunks from local RAGs for benchmark evaluation

#### 4. API Router Update (`backend/app/api/api.py`)
- Added local RAG router to the main API router
- Endpoints available at `/api/v1/local-rag/*`

### Frontend Components

#### 1. TestEvaluation.tsx Updates
- **New State Variables**:
  - `localRags` - List of registered local RAGs
  - `ragSource` - Changed from union type to string (supports local RAG IDs)
  - `showAddLocalRagModal` - Toggle for local RAG creation dialog
  - `newLocalRagName/Port/Description` - Form fields for adding RAGs

- **New Functions**:
  - `loadLocalRags()` - Fetch list of local RAGs from backend
  - `handleAddLocalRag()` - Create new local RAG configuration
  - `handleDeleteLocalRag()` - Delete a local RAG

- **Updated Functions**:
  - `getRAGAnswer()` - Now supports local RAG sources
  - `runBenchmark()` - Pre-fetches chunks from local RAGs

#### 2. UI Components
- **RAG Source Selector Section**: 
  - Radio buttons for Hybrid RAG and BioRAGent
  - Dynamic list of registered local RAGs with delete buttons
  - "Add Local RAG" button

- **Add Local RAG Modal**:
  - Form fields: Name, Port, Description
  - Shows required API endpoint format
  - Error handling and loading states
  - Displays API connectivity details

## User Flow

### Adding a Local RAG

1. User clicks "Add Local RAG" button in the RAG Sources section
2. Modal dialog appears with form fields:
   - **RAG Name**: Unique identifier (e.g., "My PDF RAG", "FAQ System")
   - **Port Number**: Port where the RAG API is running (e.g., 8001)
   - **Description** (optional): Brief description of the RAG
3. Modal shows required API endpoint format
4. User enters details and clicks "Add RAG"
5. Backend validates:
   - RAG name is unique
   - Port is valid (1-65535)
   - RAG API responds to health check
   - `/retrieve` and `/query` endpoints work
6. On success: RAG appears in the local RAGs list
7. On failure: Error message displayed in modal

### Using a Local RAG for Testing

1. User selects local RAG from radio button list
2. (Optional) Adjust Top-K and Alpha parameters
3. Enter query and click "Run Test Evaluation"
4. Backend:
   - Pre-fetches chunks from the selected local RAG
   - Runs benchmark using the local RAG as the retrieval source
   - Generates query variations
   - Calculates metrics (Recall, Precision, NDCG, MRR, etc.)
5. Results display same as Hybrid RAG evaluation

### Deleting a Local RAG

1. User clicks "Delete" button next to RAG name
2. Confirmation dialog (prevents accidental deletion)
3. On confirm: RAG is removed from backend
4. If currently selected: Source switches to Hybrid RAG
5. UI updates to remove RAG from list

## Required RAG API Format

All local RAGs MUST expose these endpoints with the specified format:

### Health Check
```
GET /health
Response: {"status": "ok"}
```

### Retrieve Endpoint
```
POST /retrieve
Request: {
  "query": "str",
  "top_k": int,
  "alpha": float (0-1)
}
Response: {
  "query": "str",
  "alpha": float,
  "chunks": [
    {
      "chunk": "str",
      "combined_score": float,
      "bm25_score": float,
      "dense_score": float
    }
  ]
}
```

### Query Endpoint (Generation)
```
POST /query
Request: {
  "query": "str",
  "top_k": int,
  "alpha": float
}
Response: {
  "answer": "str",
  "context_chunks": [
    {
      "chunk": "str",
      "combined_score": float,
      "bm25_score": float,
      "dense_score": float
    }
  ]
}
```

## Example: Running a Local RAG

Minimal implementation for a local RAG:

```python
from fastapi import FastAPI
from pydantic import BaseModel
from typing import List

app = FastAPI()

class ChunkResult(BaseModel):
    chunk: str
    combined_score: float
    bm25_score: float
    dense_score: float

class QueryRequest(BaseModel):
    query: str
    top_k: int = 5
    alpha: float = 0.6

@app.get("/health")
def health():
    return {"status": "ok"}

@app.post("/retrieve")
def retrieve(req: QueryRequest):
    # Your retrieval logic here
    chunks = get_relevant_chunks(req.query, req.top_k, req.alpha)
    return {
        "query": req.query,
        "alpha": req.alpha,
        "chunks": [
            {
                "chunk": chunk_text,
                "combined_score": score,
                "bm25_score": bm25_score,
                "dense_score": dense_score
            }
            for chunk_text, score, bm25_score, dense_score in chunks
        ]
    }

@app.post("/query")
def query(req: QueryRequest):
    # Retrieve context
    chunks = get_relevant_chunks(req.query, req.top_k, req.alpha)
    context = "\n\n".join([c[0] for c in chunks])
    
    # Generate answer using LLM
    answer = llm_generate_answer(req.query, context)
    
    return {
        "answer": answer,
        "context_chunks": [
            {
                "chunk": chunk_text,
                "combined_score": score,
                "bm25_score": bm25_score,
                "dense_score": dense_score
            }
            for chunk_text, score, bm25_score, dense_score in chunks
        ]
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="http://localhost", port=8001)
```

## Data Storage

**Important Note**: Current implementation uses in-memory storage for local RAG configurations. This means:
- RAG configurations are lost on server restart
- Not suitable for production use without persistence

### Future Enhancement: Database Persistence
To make this production-ready, add:
1. Database model for local RAGs
2. ORM integration (SQLAlchemy)
3. Store RAG configurations in persistent database
4. Add authentication/authorization for multi-user scenarios

## Metrics Available

When testing local RAGs, you get all standard evaluation metrics:

### Retrieval Metrics
- **Recall@K**: Proportion of relevant chunks found
- **Precision@K**: Proportion of retrieved chunks that are relevant
- **NDCG@K**: Normalized Discounted Cumulative Gain (when scores available)
- **MRR**: Mean Reciprocal Rank (when scores available)
- **Hit Rate**: Whether any relevant chunk was retrieved

### Generation Metrics (Automatic)
When retrieval completes:
- Faithfulness rate (how accurate is the answer?)
- Hallucination rate (wrong claims)
- Preci sion & F1 scores
- Sentence-by-sentence analysis

### Context Quality
- Context Sensitivity Score (from LLM judge)
- Multi-judge consensus (Gemini + Groq if available)

## Technical Details

### Port Binding
- Ensure your local RAG is actually running on the specified port
- Use `http://localhost:{port}` format
- Test with a simple `curl http://localhost:8001/health` before adding

### Error Handling
- Connection refused → RAG not running on specified port
- HTTP 5xx errors → RAG implementation error
- Empty response → LLM blocked the response (safety filter)
- Timeout → RAG is too slow (30s limit for retrieval, 60s for query)

### Rate Limiting
- RAG source selection: No limit
- Adding/deleting RAGs: 10/minute per IP
- Chunking retrieval: 30/minute per IP
- Running benchmarks: 30/minute per IP

## Troubleshooting

### "Could not connect to RAG"
- Check that your RAG API is running
- Check port number is correct
- Run: `curl http://localhost:{port}/health`

### "Health check returned non-ok status"
- Your `/health` endpoint must return `{"status": "ok"}`
- Fix your RAG's health endpoint

### "Local RAG returned empty/slow answer"
- Increase top_k parameter
- Check LLM configuration
- Ensure document/index is loaded in your RAG

### "Chunks have zero scores"
- Scoring is optional (bm25_score, dense_score can be 0)
- But combined_score should reflect overall relevance

## Files Modified/Created

### Backend
✅ Created: `backend/app/services/local_rag_service.py`
✅ Created: `backend/app/routes/local_rag.py`
✅ Updated: `backend/app/api/api.py`
✅ Updated: `backend/app/routes/retrieval_evaluation.py`

### Frontend
✅ Updated: `frontend/src/pages/TestEvaluation.tsx`

## Testing the Implementation

1. Start the backend server
2. Start your local RAG on a port (e.g., 8001)
3. Open Test Evaluation page
4. Click "Add Local RAG"
5. Fill in name and port
6. Test adding, using, and deleting RAGs

## Next Steps

1. **Database Persistence**: Store RAG configs in database
2. **RAG Management Page**: Dedicated page for managing local RAGs
3. **Health Monitoring**: Dashboard showing health status of all RAGs
4. **Authentication**: Require login before adding RAGs
5. **Output Logging**: Save evaluation runs for all RAG sources
6. **Batch Testing**: Test multiple RAGs against same queries
7. **Performance Comparisons**: Side-by-side evaluation of RAGs

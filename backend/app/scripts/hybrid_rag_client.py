import os
import logging
import requests
from typing import Optional, List, Dict, Any
from app.utils.rag_response import extract_generated_answer

logger = logging.getLogger(__name__)

# URL where the hybrid RAG API is running — override via HYBRID_RAG_URL env variable
HYBRID_RAG_URL = os.getenv("HYBRID_RAG_URL", "http://localhost:8001")


def get_hybrid_rag_chunks(query: str, top_k: int = 5, alpha: float = 0.6) -> Dict[str, Any]:
    """Call the hybrid RAG /retrieve endpoint and return chunks plus a context string.

    Returns:
        dict with keys:
            - context (str): chunk texts joined by newlines, ready for RAG evaluation
            - chunks (list): raw chunk dicts with combined_score, bm25_score, dense_score
            - error (str): empty on success
    """
    payload = {"query": query, "top_k": top_k, "alpha": alpha}

    try:
        response = requests.post(
            f"{HYBRID_RAG_URL}/retrieve",
            json=payload,
            timeout=30,
        )
        response.raise_for_status()
        data = response.json()

        chunks = data.get("chunks", [])
        # Build a plain-text context string from chunk texts
        context = "\n\n".join(c["chunk"] for c in chunks if c.get("chunk"))

        return {"context": context, "chunks": chunks, "error": ""}

    except requests.exceptions.ConnectionError:
        msg = f"Could not connect to Hybrid RAG at {HYBRID_RAG_URL}. Is rag_api.py running?"
        logger.error(msg)
        return {"context": "", "chunks": [], "error": msg}
    except requests.exceptions.HTTPError as e:
        msg = f"Hybrid RAG returned HTTP {e.response.status_code}"
        logger.error(msg)
        return {"context": "", "chunks": [], "error": msg}
    except Exception as e:
        logger.exception(f"Unexpected error calling Hybrid RAG /retrieve: {e}")
        return {"context": "", "chunks": [], "error": str(e)}


def get_hybrid_rag_answer(query: str, top_k: int = 5, alpha: float = 0.6) -> Optional[Dict[str, Any]]:
    """Call the hybrid RAG /query endpoint and return answer + context.

    Returns:
        dict with keys:
            - answer (str): LLM-generated answer
            - context (str): chunk texts joined by newlines
            - chunks (list): raw chunk dicts with scores
            - error (str): empty on success
    """
    payload = {"query": query, "top_k": top_k, "alpha": alpha}

    try:
        response = requests.post(
            f"{HYBRID_RAG_URL}/query",
            json=payload,
            timeout=60,
        )
        response.raise_for_status()
        data = response.json()
        answer, answer_error = extract_generated_answer(data)
        if answer_error:
            logger.error("Hybrid RAG /query failed: %s", answer_error)
            return {"answer": "", "context": "", "chunks": [], "error": answer_error}

        chunks = data.get("context_chunks", [])
        context = "\n\n".join(c["chunk"] for c in chunks if c.get("chunk"))

        return {
            "answer": answer,
            "context": context,
            "chunks": chunks,
            "error": "",
        }

    except requests.exceptions.ConnectionError:
        msg = f"Could not connect to Hybrid RAG at {HYBRID_RAG_URL}. Is rag_api.py running?"
        logger.error(msg)
        return {"answer": "", "context": "", "chunks": [], "error": msg}
    except requests.exceptions.HTTPError as e:
        msg = f"Hybrid RAG returned HTTP {e.response.status_code}"
        logger.error(msg)
        return {"answer": "", "context": "", "chunks": [], "error": msg}
    except Exception as e:
        logger.exception(f"Unexpected error calling Hybrid RAG /query: {e}")
        return {"answer": "", "context": "", "chunks": [], "error": str(e)}


def scrape_hybrid_rag_queries(queries: List[str], top_k: int = 5, alpha: float = 0.6) -> Dict[str, List[str]]:
    """For each query retrieve chunks from the hybrid RAG and return as query -> list of chunk texts.

    Mirrors bioragent_scrape.scrape_queries interface so it can be used
    as a drop-in replacement in the benchmark pipeline.
    """
    dataset: Dict[str, List[str]] = {}
    for query in queries:
        result = get_hybrid_rag_chunks(query, top_k=top_k, alpha=alpha)
        if result["error"]:
            logger.warning(f"Hybrid RAG retrieval failed for '{query}': {result['error']}")
            dataset[query] = []
        else:
            dataset[query] = [c["chunk"] for c in result["chunks"] if c.get("chunk")]
    return dataset

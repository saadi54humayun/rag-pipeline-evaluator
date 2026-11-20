"""Service for managing and querying custom local RAG APIs."""

import requests
import logging
from typing import Optional, List, Dict, Any
from datetime import datetime
from app.database.local_rag_repository import local_rag_repository
from app.utils.rag_response import extract_generated_answer

logger = logging.getLogger(__name__)


class LocalRAGService:
    """Service to interact with custom, locally running RAG APIs.
    
    All custom RAGs must follow the standard API format specified in:
    - GET  /health          -> {"status": "ok"}
    - POST /retrieve        -> {"query": str, "alpha": float, "chunks": List[ChunkResult]}
    - POST /query           -> {"answer": str, "context_chunks": List[ChunkResult]}
    """
    
    def add_local_rag(self, name: str, port: int, description: Optional[str] = None) -> Dict[str, Any]:
        """Add a new local RAG configuration and verify connectivity.
        
        Args:
            name: Name to identify this RAG
            port: Port number where the RAG API is running
            description: Optional description of the RAG
            
        Returns:
            dict with:
                - success (bool): Whether the RAG was added successfully
                - rag_id (str): Identifier for this RAG (name)
                - message (str): Status message
                - error (str): Error message if failed
        """
        if not (1024 <= port <= 65535):
            return {
                "success": False,
                "rag_id": "",
                "message": "",
                "error": "Port must be between 1024 and 65535",
            }

        if local_rag_repository.get(name) is not None:
            return {
                "success": False,
                "rag_id": "",
                "message": "",
                "error": f"Local RAG with name '{name}' already exists",
            }

        base_url = f"http://host.docker.internal:{port}"
        
        # Test connectivity with health check
        try:
            response = requests.get(f"{base_url}/health", timeout=5)
            response.raise_for_status()
            health_data = response.json()
            
            if health_data.get("status") != "ok":
                return {
                    "success": False,
                    "rag_id": "",
                    "message": "",
                    "error": f"Health check returned non-ok status: {health_data.get('status')}"
                }
        except requests.exceptions.ConnectionError:
            return {
                "success": False,
                "rag_id": "",
                "message": "",
                "error": f"Could not connect to RAG at {base_url}. Is the RAG API running?"
            }
        except requests.exceptions.Timeout:
            return {
                "success": False,
                "rag_id": "",
                "message": "",
                "error": f"Connection to RAG at {base_url} timed out"
            }
        except Exception as e:
            return {
                "success": False,
                "rag_id": "",
                "message": "",
                "error": f"Failed to verify RAG connectivity: {str(e)}"
            }
        
        rag_doc = {
            "name": name,
            "port": port,
            "base_url": base_url,
            "description": description,
            "added_at": datetime.now().isoformat(),
            "last_tested": datetime.now().isoformat(),
            "status": "healthy",
        }
        local_rag_repository.add(rag_doc)

        return {
            "success": True,
            "rag_id": name,
            "message": f"Local RAG '{name}' added successfully and verified",
            "error": ""
        }
    
    def list_local_rags(self) -> List[Dict[str, Any]]:
        """Get list of all registered local RAGs.
        
        Returns:
            List of RAG configurations
        """
        return local_rag_repository.list_all()
    
    def get_local_rag(self, rag_id: str) -> Optional[Dict[str, Any]]:
        """Get a specific local RAG configuration.
        
        Args:
            rag_id: Name/ID of the RAG
            
        Returns:
            RAG configuration or None if not found
        """
        return local_rag_repository.get(rag_id)

    def delete_local_rag(self, rag_id: str) -> Dict[str, Any]:
        """Delete a local RAG configuration."""
        deleted = local_rag_repository.delete(rag_id)
        if not deleted:
            return {
                "success": False,
                "message": "",
                "error": f"Local RAG '{rag_id}' not found",
            }

        return {
            "success": True,
            "message": f"Local RAG '{rag_id}' deleted successfully",
            "error": ""
        }
    
    def test_local_rag(self, rag_id: str, test_query: str = "test") -> Dict[str, Any]:
        """Test connectivity and basic functionality of a local RAG.
        
        Args:
            rag_id: Name/ID of the RAG
            test_query: Query to test with
            
        Returns:
            dict with test results
        """
        rag_config = self.get_local_rag(rag_id)
        if not rag_config:
            return {
                "success": False,
                "status": "not_found",
                "message": "",
                "error": f"Local RAG '{rag_id}' not found"
            }
        
        base_url = rag_config["base_url"]
        
        try:
            # Test health endpoint
            response = requests.get(f"{base_url}/health", timeout=5)
            response.raise_for_status()
            
            # Test retrieve endpoint
            retrieve_payload = {
                "query": test_query,
                "top_k": 3,
                "alpha": 0.6
            }
            response = requests.post(
                f"{base_url}/retrieve",
                json=retrieve_payload,
                timeout=10
            )
            response.raise_for_status()
            
            local_rag_repository.update(rag_id, {
                "last_tested": datetime.now().isoformat(),
                "status": "healthy",
            })

            return {
                "success": True,
                "status": "healthy",
                "message": f"Local RAG '{rag_id}' is healthy",
                "error": ""
            }
        except Exception as e:
            logger.error(f"Health check failed for local RAG '{rag_id}': {e}")
            local_rag_repository.update(rag_id, {"status": "unhealthy"})

            return {
                "success": False,
                "status": "unhealthy",
                "message": "",
                "error": f"Health check failed: {str(e)}"
            }
    
    def get_local_rag_chunks(self, rag_id: str, query: str, top_k: int = 5, alpha: float = 0.6) -> Dict[str, Any]:
        """Retrieve chunks from a local RAG.
        
        Args:
            rag_id: Name/ID of the RAG
            query: Query string
            top_k: Number of top chunks to retrieve
            alpha: BM25 weight (if supported by RAG)
            
        Returns:
            dict with:
                - context (str): chunk texts joined by newlines
                - chunks (list): raw chunk dicts
                - error (str): error message if failed
        """
        rag_config = self.get_local_rag(rag_id)
        if not rag_config:
            return {
                "context": "",
                "chunks": [],
                "error": f"Local RAG '{rag_id}' not found"
            }
        
        base_url = rag_config["base_url"]
        payload = {
            "query": query,
            "top_k": top_k,
            "alpha": alpha
        }
        
        try:
            response = requests.post(
                f"{base_url}/retrieve",
                json=payload,
                timeout=30
            )
            response.raise_for_status()
            data = response.json()
            
            chunks = data.get("chunks", [])
            # Build context string from chunk texts
            context = "\n\n".join(
                c["chunk"] for c in chunks 
                if c.get("chunk")
            )
            
            return {
                "context": context,
                "chunks": chunks,
                "error": ""
            }
        except requests.exceptions.ConnectionError:
            msg = f"Could not connect to local RAG '{rag_id}' at {base_url}"
            logger.error(msg)
            return {"context": "", "chunks": [], "error": msg}
        except requests.exceptions.HTTPError as e:
            msg = f"Local RAG '{rag_id}' returned HTTP {e.response.status_code}"
            logger.error(msg)
            return {"context": "", "chunks": [], "error": msg}
        except Exception as e:
            logger.exception(f"Error retrieving from local RAG '{rag_id}': {e}")
            return {"context": "", "chunks": [], "error": str(e)}
    
    def get_local_rag_answer(self, rag_id: str, query: str, top_k: int = 5, alpha: float = 0.6) -> Dict[str, Any]:
        """Get an answer from a local RAG.
        
        Args:
            rag_id: Name/ID of the RAG
            query: Query string
            top_k: Number of context chunks to use
            alpha: BM25 weight (if supported by RAG)
            
        Returns:
            dict with:
                - answer (str): LLM-generated answer
                - context (str): chunk texts used for context
                - chunks (list): raw chunk dicts
                - error (str): error message if failed
        """
        rag_config = self.get_local_rag(rag_id)
        if not rag_config:
            return {
                "answer": "",
                "context": "",
                "chunks": [],
                "error": f"Local RAG '{rag_id}' not found"
            }
        
        base_url = rag_config["base_url"]
        payload = {
            "query": query,
            "top_k": top_k,
            "alpha": alpha
        }
        
        try:
            response = requests.post(
                f"{base_url}/query",
                json=payload,
                timeout=60
            )
            response.raise_for_status()
            data = response.json()
            answer, answer_error = extract_generated_answer(data)
            if answer_error:
                logger.error("Local RAG '%s' /query failed: %s", rag_id, answer_error)
                return {"answer": "", "context": "", "chunks": [], "error": answer_error}
            
            chunks = data.get("context_chunks", [])
            context = "\n\n".join(
                c["chunk"] for c in chunks 
                if c.get("chunk")
            )
            
            return {
                "answer": answer,
                "context": context,
                "chunks": chunks,
                "error": ""
            }
        except requests.exceptions.ConnectionError:
            msg = f"Could not connect to local RAG '{rag_id}' at {base_url}"
            logger.error(msg)
            return {"answer": "", "context": "", "chunks": [], "error": msg}
        except requests.exceptions.HTTPError as e:
            msg = f"Local RAG '{rag_id}' returned HTTP {e.response.status_code}"
            logger.error(msg)
            return {"answer": "", "context": "", "chunks": [], "error": msg}
        except Exception as e:
            logger.exception(f"Error querying local RAG '{rag_id}': {e}")
            return {"answer": "", "context": "", "chunks": [], "error": str(e)}
    
    def scrape_local_rag_queries(self, rag_id: str, queries: List[str], top_k: int = 5, alpha: float = 0.6) -> Dict[str, List[str]]:
        """Scrape results from a local RAG for multiple queries.
        
        Returns query -> list of chunk texts mapping.
        Mirrors the interface of bioragent_scrape & hybrid_rag_client for consistency.
        
        Args:
            rag_id: Name/ID of the RAG
            queries: List of query strings
            top_k: Number of chunks to retrieve per query
            alpha: BM25 weight (if supported)
            
        Returns:
            dict mapping query string to list of chunk texts
        """
        rag_config = self.get_local_rag(rag_id)
        if not rag_config:
            logger.error(f"Local RAG '{rag_id}' not found")
            return {q: [] for q in queries}
        
        result_map = {}
        
        for query in queries:
            try:
                retrieved = self.get_local_rag_chunks(rag_id, query, top_k, alpha)
                if retrieved["error"]:
                    logger.warning(f"Error retrieving for query '{query}': {retrieved['error']}")
                    result_map[query] = []
                else:
                    # Extract chunk texts
                    chunks = [c.get("chunk", "") for c in retrieved.get("chunks", []) if c.get("chunk")]
                    result_map[query] = chunks
            except Exception as e:
                logger.error(f"Error processing query '{query}': {e}")
                result_map[query] = []
        
        return result_map


# Global service instance
local_rag_service = LocalRAGService()

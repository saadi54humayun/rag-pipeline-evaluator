"""MongoDB-backed store for local RAG configurations.

Replaces the in-memory dict in LocalRAGService so that configurations
survive process restarts and are shared across workers.
"""

import logging
from typing import Any, Dict, List, Optional

from pymongo.errors import DuplicateKeyError

from app.database.connection import db_manager

logger = logging.getLogger(__name__)


class LocalRAGRepository:
    _index_ensured = False

    def _get_collection(self):
        if not db_manager.is_connected():
            raise RuntimeError("Database not connected")
        col = db_manager.get_database()["local_rags"]
        LocalRAGRepository._index_ensured = True
        return col

    def add(self, rag_data: Dict[str, Any]) -> None:
        """Persist a new RAG config. Raises ValueError if name already exists."""
        col = self._get_collection()
        doc = {**rag_data, "_id": rag_data["name"]}
        try:
            col.insert_one(doc)
        except DuplicateKeyError:
            raise ValueError(f"Local RAG with name '{rag_data['name']}' already exists")

    def get(self, name: str) -> Optional[Dict[str, Any]]:
        """Return the RAG config for this name, or None."""
        col = self._get_collection()
        doc = col.find_one({"_id": name})
        if doc:
            doc.pop("_id", None)
        return doc

    def list_all(self) -> List[Dict[str, Any]]:
        """Return all registered RAG configs."""
        col = self._get_collection()
        docs = list(col.find())
        for doc in docs:
            doc.pop("_id", None)
        return docs

    def delete(self, name: str) -> bool:
        """Delete a RAG config. Returns True if deleted, False if not found."""
        col = self._get_collection()
        result = col.delete_one({"_id": name})
        return result.deleted_count > 0

    def update(self, name: str, fields: Dict[str, Any]) -> None:
        """Partial update of a RAG config document."""
        col = self._get_collection()
        col.update_one({"_id": name}, {"$set": fields})


local_rag_repository = LocalRAGRepository()

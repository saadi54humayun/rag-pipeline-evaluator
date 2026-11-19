"""MongoDB-backed store for OTPs and pending registrations.

Replaces the in-memory dicts in AuthService so that state is shared
across all workers and survives process restarts.

Each document is keyed by email and contains:
  - The OTP entry (code, purpose, attempt counter, lockout)
  - The pending_user payload (only for registration flow)

TTL: MongoDB automatically expires documents once `expires_at` is past,
using a sparse background index created on first collection access.
"""

import logging
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from app.database.connection import db_manager

logger = logging.getLogger(__name__)


def _as_utc(dt: Optional[datetime]) -> Optional[datetime]:
    """Ensure a datetime is timezone-aware UTC. PyMongo may return naive datetimes."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


class OTPRepository:
    _index_ensured = False

    def _get_collection(self):
        if not db_manager.is_connected():
            raise RuntimeError("Database not connected")
        col = db_manager.get_database()["pending_auth"]
        if not OTPRepository._index_ensured:
            col.create_index("expires_at", expireAfterSeconds=0, sparse=True)
            OTPRepository._index_ensured = True
            logger.info("pending_auth TTL index ensured")
        return col

    def upsert(self, email: str, data: Dict[str, Any]) -> None:
        """Insert or replace the pending_auth document for this email."""
        col = self._get_collection()
        doc = {**data, "_id": email}
        col.replace_one({"_id": email}, doc, upsert=True)

    def get(self, email: str) -> Optional[Dict[str, Any]]:
        """Return the pending_auth document for this email, or None."""
        col = self._get_collection()
        return col.find_one({"_id": email})

    def delete(self, email: str) -> None:
        """Delete the pending_auth document for this email."""
        col = self._get_collection()
        col.delete_one({"_id": email})

    def update_attempts(
        self,
        email: str,
        attempts: int,
        locked_until: Optional[datetime] = None,
        cancel_pending: bool = False,
    ) -> None:
        """Persist an incremented attempt counter and optionally record a lockout.

        When locked_until is set:
          - extends expires_at to the lockout deadline (keeps the doc alive for
            the lockout period even if the original OTP TTL was shorter)
          - nullifies the OTP so it cannot be used after lockout
        When cancel_pending is True:
          - clears pending_user, aborting the in-flight registration
        """
        col = self._get_collection()
        fields: Dict[str, Any] = {"attempts": attempts}
        if locked_until is not None:
            fields["locked_until"] = locked_until
            fields["expires_at"] = locked_until
            fields["otp"] = None
        if cancel_pending:
            fields["pending_user"] = None
        col.update_one({"_id": email}, {"$set": fields})


otp_repository = OTPRepository()

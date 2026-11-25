"""In-memory prototype store for quotes and policies.

Resets on server restart. README and UI explicitly label this as a prototype
register, not a production ledger. No DB dependency.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Dict, List, Optional

# ── Storage containers ────────────────────────────────────────────────────────
_quotes: Dict[str, dict] = {}
_policies: Dict[str, dict] = {}


# ── Quote store ───────────────────────────────────────────────────────────────


def save_quote(quote_data: dict) -> str:
    """Persist quote data and return a short ID."""
    qid = "Q-" + str(uuid.uuid4())[:6].upper()
    _quotes[qid] = {**quote_data, "quote_id": qid, "created_at": _now()}
    return qid


def get_quote(quote_id: str) -> Optional[dict]:
    return _quotes.get(quote_id)


# ── Policy store ──────────────────────────────────────────────────────────────


def save_policy(policy_data: dict) -> dict:
    """Persist policy record and return it with generated policy_id."""
    pid = "POL-" + str(uuid.uuid4())[:8].upper()
    record = {**policy_data, "policy_id": pid, "created_at": _now(), "status": "Active"}
    _policies[pid] = record
    return record


def get_policy(policy_id: str) -> Optional[dict]:
    return _policies.get(policy_id)


def list_policies(
    district: Optional[str] = None,
    season: Optional[str] = None,
    risk_tier: Optional[int] = None,
) -> List[dict]:
    result = list(_policies.values())
    if district:
        result = [p for p in result if p["district"].lower() == district.lower()]
    if season:
        result = [p for p in result if p["season"].lower() == season.lower()]
    if risk_tier is not None:
        result = [p for p in result if p["risk_tier"] == risk_tier]
    return sorted(result, key=lambda p: p["created_at"], reverse=True)


def _now() -> str:
    return datetime.now(tz=timezone.utc).isoformat()

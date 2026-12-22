"""In-memory session state store with immutable governance audit trail & SHA-256 hashing."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from app.data_loader import get_index
from app.models import (
    CorporateActionEvent,
    DivisorAdjustmentResult,
    IndexBasket,
    RebalanceDiffResult,
)


def compute_basket_hash(basket: IndexBasket) -> str:
    """Compute a deterministic short SHA-256 digest of constituent weights, prices & divisor."""
    canonical = {
        "index_id": basket.id,
        "divisor": round(basket.divisor, 6),
        "index_level": round(basket.index_level, 4),
        "constituents": sorted(
            [
                {
                    "ticker": c.ticker,
                    "weight": round(c.weight, 4),
                    "price": round(c.price, 2),
                    "float_shares_mn": round(c.float_shares_mn, 4),
                }
                for c in basket.constituents
            ],
            key=lambda x: x["ticker"],
        ),
    }
    raw = json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:12]


@dataclass
class ApprovalLogEntry:
    id: str
    timestamp: str
    decision: str  # "APPROVED" | "REJECTED" | "APPLIED" | "SIMULATED"
    action_type: str
    summary: str
    reviewer_note: str
    before_hash: str
    after_hash: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "timestamp": self.timestamp,
            "decision": self.decision,
            "action_type": self.action_type,
            "summary": self.summary,
            "reviewer_note": self.reviewer_note,
            "before_hash": self.before_hash,
            "after_hash": self.after_hash,
        }


@dataclass
class PendingApproval:
    id: str
    action_type: str
    title: str
    summary: str
    before_hash: str
    after_hash: str
    created_at: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "action_type": self.action_type,
            "title": self.title,
            "summary": self.summary,
            "before_hash": self.before_hash,
            "after_hash": self.after_hash,
            "created_at": self.created_at,
        }


@dataclass
class GovernanceSession:
    thread_id: str
    baseline_basket: IndexBasket
    working_basket: IndexBasket
    excluded_sectors: list[str] = field(default_factory=list)
    last_rebalance: RebalanceDiffResult | None = None
    last_divisor_preview: DivisorAdjustmentResult | None = None
    last_corporate_action: CorporateActionEvent | None = None
    applied_corporate_actions: list[str] = field(default_factory=list)
    pending_approval: PendingApproval | None = None
    approval_log: list[ApprovalLogEntry] = field(default_factory=list)
    executive_commentary: dict[str, Any] | None = None
    last_assistant_note: str = ""
    breaches_initial: int = 0
    _event_counter: int = 0

    def next_entry_id(self, prefix: str = "log") -> str:
        self._event_counter += 1
        return f"{prefix}-{self._event_counter:03d}"

    def record_log(
        self,
        *,
        decision: str,
        action_type: str,
        summary: str,
        reviewer_note: str = "",
        before_hash: str,
        after_hash: str,
    ) -> ApprovalLogEntry:
        entry = ApprovalLogEntry(
            id=self.next_entry_id("apr"),
            timestamp=datetime.now(UTC).isoformat(),
            decision=decision,
            action_type=action_type,
            summary=summary,
            reviewer_note=reviewer_note.strip(),
            before_hash=before_hash,
            after_hash=after_hash,
        )
        self.approval_log.append(entry)
        return entry


class SessionStore:
    """Thread-keyed in-memory session repository (resettable for local demos)."""

    def __init__(self) -> None:
        self._sessions: dict[str, GovernanceSession] = {}

    def create_or_reset(self, thread_id: str, index_id: str) -> GovernanceSession:
        baseline = get_index(index_id)
        session = GovernanceSession(
            thread_id=thread_id,
            baseline_basket=baseline,
            working_basket=baseline.model_copy(deep=True),
        )
        self._sessions[thread_id] = session
        return session

    def get(self, thread_id: str) -> GovernanceSession:
        if thread_id not in self._sessions:
            raise KeyError(f"Unknown session thread_id: {thread_id}")
        return self._sessions[thread_id]

    def get_or_create(self, thread_id: str, index_id: str) -> GovernanceSession:
        existing = self._sessions.get(thread_id)
        if existing and existing.baseline_basket.id == index_id:
            return existing
        return self.create_or_reset(thread_id, index_id)


session_store = SessionStore()

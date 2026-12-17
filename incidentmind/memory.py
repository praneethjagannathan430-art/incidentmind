"""Thin wrapper around the Hindsight client.

Everything IncidentMind knows about past incidents lives in one Hindsight
memory bank. This module is the only place that talks to Hindsight:

* retain  - store post-mortems, new resolutions and on-call feedback
* recall  - pull the memories relevant to a new alert
"""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Iterator

from hindsight_client import Hindsight

from . import config

BANK_MISSION = (
    "You are the long-term memory of an SRE on-call team at Ledgerly, a payments "
    "company. Remember every production incident: the alert and symptoms, the "
    "affected service, the root cause, the exact fix, who fixed it, how long it "
    "took, and the lesson learned. Also remember feedback from on-call engineers "
    "about which suggestions worked and which did not."
)

RETAIN_MISSION = (
    "Extract facts about production incidents: service names, error messages, "
    "metrics, root causes, remediation commands and steps, time to resolve, "
    "people involved, and lessons learned. Keep incident IDs (like INC-2041) "
    "attached to the facts they belong to."
)


@dataclass
class Memory:
    text: str
    type: str | None
    occurred: str | None
    document_id: str | None
    tags: list[str]


class IncidentMemory:
    def __init__(self, bank_id: str | None = None) -> None:
        self.bank_id = bank_id or config.BANK_ID

    @contextmanager
    def _client(self) -> Iterator[Hindsight]:
        """A fresh client per operation.

        The client keeps an aiohttp session bound to one event loop, so sharing
        one instance across web-server worker threads fails. Opening and
        closing a client per call is cheap and always safe.
        """
        client = Hindsight(
            base_url=config.HINDSIGHT_API_URL,
            api_key=config.HINDSIGHT_API_KEY or None,
            timeout=120.0,
        )
        try:
            yield client
        finally:
            client.close()

    # ------------------------------------------------------------------ setup
    def ensure_bank(self) -> None:
        """Create (or update) the bank with an SRE-focused mission."""
        with self._client() as c:
            c.create_bank(
                bank_id=self.bank_id,
                name="IncidentMind - Ledgerly SRE",
                mission=BANK_MISSION,
                retain_mission=RETAIN_MISSION,
            )

    def reset(self) -> None:
        """Delete the bank so a demo can start from an empty memory."""
        try:
            with self._client() as c:
                c.delete_bank(bank_id=self.bank_id)
        except Exception:
            pass  # bank did not exist yet

    # ----------------------------------------------------------------- retain
    def retain_postmortems(self, incidents: list[dict]) -> int:
        items = [
            {
                "content": format_postmortem(inc),
                "context": "incident post-mortem",
                "timestamp": inc["date"],
                "document_id": inc["id"],
                "tags": [f"service:{inc['service']}", f"severity:{inc['severity']}"],
                "metadata": {"incident_id": inc["id"], "service": inc["service"]},
            }
            for inc in incidents
        ]
        with self._client() as c:
            c.retain_batch(bank_id=self.bank_id, items=items)
        return len(items)

    def retain_resolution(
        self,
        incident_id: str,
        service: str,
        alert: str,
        root_cause: str,
        fix: str,
        resolved_by: str,
        minutes: int | None,
    ) -> None:
        when = datetime.now(timezone.utc)
        parts = [
            f"Incident {incident_id} on {service} was resolved by {resolved_by}.",
            f"Alert and symptoms: {alert}",
            f"Root cause: {root_cause}",
            f"Fix that worked: {fix}",
        ]
        if minutes:
            parts.append(f"Time to resolve: {minutes} minutes.")
        with self._client() as c:
            c.retain(
                bank_id=self.bank_id,
                content="\n".join(parts),
                context="incident resolution logged by on-call engineer",
                timestamp=when,
                document_id=incident_id,
                tags=[f"service:{service}"],
                metadata={"incident_id": incident_id, "service": service},
            )

    def retain_feedback(self, alert: str, suggestion: str, helpful: bool, note: str) -> None:
        verdict = "worked" if helpful else "did NOT work"
        content = (
            f"On-call feedback: for the alert '{alert}', IncidentMind suggested: "
            f"{suggestion}\nThe engineer reported that this suggestion {verdict}. "
            f"Engineer's note: {note or 'none'}"
        )
        with self._client() as c:
            c.retain(
                bank_id=self.bank_id,
                content=content,
                context="on-call engineer feedback on an IncidentMind suggestion",
                timestamp=datetime.now(timezone.utc),
            )

    # ----------------------------------------------------------------- recall
    def recall(self, alert: str, service: str | None = None) -> list[Memory]:
        kwargs = {}
        if service:
            # Prefer memories about this service, but still allow untagged
            # facts (such as feedback) to come back.
            kwargs = {"tags": [f"service:{service}"], "tags_match": "any"}
        with self._client() as c:
            res = c.recall(
                bank_id=self.bank_id,
                query=alert,
                budget="mid",
                max_tokens=3000,
                **kwargs,
            )
        return [
            Memory(
                text=r.text,
                type=r.type,
                occurred=r.occurred_start or r.mentioned_at,
                document_id=r.document_id,
                tags=r.tags or [],
            )
            for r in res.results
        ]

    def count(self) -> int:
        with self._client() as c:
            res = c.list_memories(bank_id=self.bank_id, limit=1)
        return getattr(res, "total", None) or 0


def format_postmortem(inc: dict) -> str:
    return (
        f"Post-mortem {inc['id']} ({inc['severity']}) on {inc['service']}: {inc['title']}.\n"
        f"Symptoms: {inc['symptoms']}\n"
        f"Root cause: {inc['root_cause']}\n"
        f"Resolution: {inc['resolution']}\n"
        f"Time to resolve: {inc['time_to_resolve_min']} minutes. Resolved by {inc['resolved_by']}.\n"
        f"Lesson learned: {inc['lesson']}"
    )

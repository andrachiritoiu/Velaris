"""Correlate laboratory hop metadata with independent receiver verdicts."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import asdict, dataclass
from hashlib import sha256
from hmac import compare_digest
import json
from math import isfinite
import re
from typing import Any

from lab.models import FrameObservation, ReceiverOutcome, ReceiverVerdict, RunContext


_SHA256_HEX = re.compile(r"[0-9a-f]{64}")
_DELIVERED = frozenset({ReceiverOutcome.ACCEPTED, ReceiverOutcome.PLAINTEXT_CANARY})


def _public_digest(value: str | None) -> str | None:
    return value if isinstance(value, str) and _SHA256_HEX.fullmatch(value) else None


def _public_event(event: FrameObservation | ReceiverVerdict) -> dict[str, Any]:
    return {
        "index": event.index,
        "timestamp": event.timestamp if isfinite(event.timestamp) else None,
        "context": asdict(event.context),
        "route_id": event.route_id,
        "probe_id": event.probe_id,
        "delivery_id": event.delivery_id,
        "session_id": event.session_id,
        "sequence": event.sequence,
    }


def _reference(metadata: dict[str, Any]) -> str:
    encoded = json.dumps(metadata, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    return f"p6-{sha256(encoded).hexdigest()}"


@dataclass(frozen=True, slots=True)
class DeliveryEvidence:
    """A check of a single delivery attempt, containing public lab metadata."""

    verdict: ReceiverVerdict
    hops: tuple[FrameObservation, ...]
    expected_path: tuple[str, ...]
    expected_receiver_id: str
    expected_payload_digest: str | None
    expected_session_id: str | None
    expected_outcome: ReceiverOutcome
    require_protected: bool
    expected_context: RunContext | None
    expected_route_id: str | None
    expected_probe_id: str | None
    problems: tuple[str, ...]

    @property
    def passed(self) -> bool:
        return not self.problems

    @property
    def evidence_ref(self) -> str:
        return _reference(self._public_metadata())

    def _public_metadata(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "problems": list(self.problems),
            "expected": {
                "context": asdict(self.expected_context) if self.expected_context is not None else None,
                "route_id": self.expected_route_id,
                "probe_id": self.expected_probe_id,
                "path": list(self.expected_path),
                "receiver_id": self.expected_receiver_id,
                "payload_digest": _public_digest(self.expected_payload_digest),
                "session_id": self.expected_session_id,
                "outcome": self.expected_outcome.value,
                "require_protected": self.require_protected,
            },
            "receiver_verdict": {
                **_public_event(self.verdict),
                "receiver_id": self.verdict.receiver_id,
                "outcome": self.verdict.outcome.value,
                "payload_digest": _public_digest(self.verdict.payload_digest),
            },
            "hop_observations": [
                {
                    **_public_event(hop),
                    "component_id": hop.component_id,
                    "frame_digest": _public_digest(hop.frame_digest),
                    "frame_size": hop.frame_size,
                    "plaintext_canary_seen": hop.plaintext_canary_seen,
                }
                for hop in self.hops
            ],
        }

    def as_dict(self) -> dict[str, Any]:
        """Return the evidence reference and serializable public metadata."""
        metadata = self._public_metadata()
        return {"evidence_ref": _reference(metadata), **metadata}


def observe_delivery(
    verdict: ReceiverVerdict,
    hops: Iterable[FrameObservation],
    *,
    expected_path: tuple[str, ...],
    expected_receiver_id: str,
    expected_payload_digest: str | None,
    expected_session_id: str | None,
    expected_outcome: ReceiverOutcome = ReceiverOutcome.ACCEPTED,
    require_protected: bool = True,
    expected_context: RunContext | None = None,
    expected_route_id: str | None = None,
    expected_probe_id: str | None = None,
) -> DeliveryEvidence:
    """Check one delivery using hop records in their original journal order.

    A caller can pass a whole journal. Matching delivery IDs must still agree
    with the receiver's context and describe the exact independently supplied
    path. A passing rejection means the expected receiver refusal was observed.
    """
    observed = tuple(hop for hop in hops if hop.delivery_id == verdict.delivery_id)
    problems: list[str] = []
    if expected_context is not None and verdict.context != expected_context:
        problems.append("run_context_mismatch")
    if expected_route_id is not None and verdict.route_id != expected_route_id:
        problems.append("route_mismatch")
    if expected_probe_id is not None and verdict.probe_id != expected_probe_id:
        problems.append("probe_mismatch")
    if verdict.receiver_id != expected_receiver_id:
        problems.append("receiver_mismatch")
    if verdict.session_id != expected_session_id:
        problems.append("session_mismatch")
    if verdict.outcome != expected_outcome:
        problems.append("outcome_mismatch")

    delivered = expected_outcome in _DELIVERED
    if tuple(hop.component_id for hop in observed) != expected_path or (delivered and not observed):
        problems.append("path_mismatch")
    if any(
        (hop.context, hop.route_id, hop.probe_id, hop.session_id, hop.sequence)
        != (verdict.context, verdict.route_id, verdict.probe_id, verdict.session_id, verdict.sequence)
        for hop in observed
    ):
        problems.append("hop_metadata_mismatch")

    events = (*observed, verdict)
    if any(event.index < 1 or not isfinite(event.timestamp) for event in events) or any(
        earlier.index >= later.index or earlier.timestamp > later.timestamp
        for earlier, later in zip(events, events[1:])
    ):
        problems.append("event_order_invalid")
    if observed and (
        any(_public_digest(hop.frame_digest) is None or hop.frame_size < 1 for hop in observed)
        or len({(hop.frame_digest, hop.frame_size) for hop in observed}) != 1
    ):
        problems.append("wire_observation_mismatch")

    if delivered:
        expected_digest = _public_digest(expected_payload_digest)
        received_digest = _public_digest(verdict.payload_digest)
        if not expected_digest or not received_digest or not compare_digest(expected_digest, received_digest):
            problems.append("payload_digest_mismatch")
    elif expected_payload_digest is not None or verdict.payload_digest is not None:
        problems.append("unexpected_payload_digest")

    if require_protected and (
        not verdict.session_id or (delivered and verdict.sequence <= 0)
        or any(hop.plaintext_canary_seen for hop in observed)
    ):
        problems.append("protected_transport_unverified")
    if expected_outcome == ReceiverOutcome.PLAINTEXT_CANARY and (
        verdict.session_id is not None or verdict.sequence != 0
        or not all(hop.plaintext_canary_seen for hop in observed)
    ):
        problems.append("plaintext_canary_unverified")

    return DeliveryEvidence(
        verdict=verdict,
        hops=observed,
        expected_path=expected_path,
        expected_receiver_id=expected_receiver_id,
        expected_payload_digest=expected_payload_digest,
        expected_session_id=expected_session_id,
        expected_outcome=expected_outcome,
        require_protected=require_protected,
        expected_context=expected_context,
        expected_route_id=expected_route_id,
        expected_probe_id=expected_probe_id,
        problems=tuple(problems),
    )

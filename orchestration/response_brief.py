"""Build a defensive SOC brief from authoritative P1/P6 records and the P8 playbook."""

import asyncio
from datetime import datetime, timezone
import json
import os

import httpx
from pydantic import Field, StrictInt

from models.operations import IncidentType, RunStage, TestVerdict
from models.response_brief import BriefAction, BriefFact, BriefService, ResponseBrief
from models.topology import ContractModel, EncryptionType
from orchestration.workflow import RunRecord, Workflow, WorkflowError


class _Priorities(ContractModel):
    facts: list[StrictInt] = Field(max_length=5)
    actions: list[str] = Field(max_length=12)


async def _model_priorities(model: str, review: dict) -> _Priorities:
    prompt = (
        "Prioritize a human review of a synthetic SOC incident. Return the numbers of up to five supplied facts "
        "that matter most and the IDs of supplied actions that should lead their phase. Prioritize confirmed "
        "exposure, unresolved critical services, and evidence gaps. Use only identifiers in the input."
    )
    async with asyncio.timeout(25), httpx.AsyncClient(trust_env=False, follow_redirects=False) as client:
        response = await client.post("http://127.0.0.1:11434/api/chat", timeout=20, json={
            "model": model,
            "stream": False,
            "format": _Priorities.model_json_schema(),
            "options": {"temperature": 0, "num_predict": 384},
            "messages": [{"role": "system", "content": prompt}, {"role": "user", "content": json.dumps(review)}],
        })
        response.raise_for_status()
        return _Priorities.model_validate_json(response.json()["message"]["content"])


def _action(identifier, phase, owner, action, check) -> BriefAction:
    return BriefAction(id=identifier, phase=phase, owner=owner, action=action, completion_check=check)


def _playbook(facts: list[BriefFact], services: list[BriefService], incident: IncidentType | None) -> list[BriefAction]:
    actions = [_action("preserve", "Triage", "SOC", "Preserve the run revision and link each decision to its available evidence.",
                       "The incident owner can reopen the referenced proof and identify what is still unknown.")]
    if not facts or any(fact.kind == "evidence_gap" for fact in facts):
        actions.append(_action("fill-evidence-gap", "Triage", "SOC", "Check route availability and the configured key source before repeating the controlled scan.",
                               "Each unverified route has a receiver proof or a recorded reason it could not be tested."))
    if any(service.status == "blocked" and service.priority == 5 for service in services):
        actions.append(_action("escalate", "Triage", "Incident Manager", "Assign a lead and notify the owner of each blocked priority-5 service.",
                               "The service owners acknowledge the impact and the next review time."))
    if any(fact.kind == "exposure" for fact in facts):
        actions.extend([
            _action("contain-plaintext", "Containment", "SOC", "Treat observed plaintext routes as exposed. Restrict sensitive traffic on routes that still lack a passing protected retest.",
                    "Sensitive traffic uses only a policy-compliant, verified path."),
            _action("protect", "Mitigation", "Keys", "For exposed services that still need protection, establish fresh authenticated AES-256-GCM sessions using a key source allowed by client policy.",
                    "A fresh retest matches the payload and the expected key source without the plaintext canary at the hops."),
        ])
    if incident == IncidentType.GATEWAY_QUARANTINED:
        actions.extend([
            _action("contain-gateway", "Containment", "NetOps", "Keep the affected gateway isolated and exclude routes that traverse it.",
                    "No candidate allocation uses the affected gateway or a disallowed shared dependency."),
            _action("replace-sessions", "Mitigation", "Keys", "Retire sessions tied to the affected gateway and establish fresh sessions on approved paths.",
                    "Receiver proofs identify new sessions on the approved route."),
        ])
    elif incident == IncidentType.SATELLITE_LOSS:
        actions.append(_action("exclude-satellite", "Containment", "NetOps", "Exclude the lost satellite and check shared dependencies and surviving capacity.",
                               "Candidate routes avoid the unavailable component and fit reserved capacity."))
    elif incident == IncidentType.QKD_UNAVAILABLE:
        actions.append(_action("key-outage", "Mitigation", "Keys", "Check the affected emulated QKD pool and establish authenticated PQC sessions only for clients whose policy allows PQC.",
                               "Allowed fallback sessions pass a fresh delivery check. QKD-only services wait for usable QKD keys."))
    if any(fact.kind == "validation_failure" for fact in facts):
        actions.append(_action("hold-failed-route", "Containment", "NetOps", "Hold changes on failed validation paths and preserve the failing observation for the SOC analyst.",
                               "A new approved path passes receiver validation or the service remains open."))
    if incident is not None:
        actions.append(_action("restore", "Recovery", "NetOps", "Review the current recovery plan, reserve working allocations, and approve eligible routes in service-priority order.",
                               "Every executed allocation fits available capacity, route dependencies, and client key policy."))
    actions.append(_action("verify", "Validation and handoff", "Assurance", "Check the actual receiver outcome, expected payload, route, and key source before closing recovery.",
                           "Each service has a linked successful receiver proof or an explicit open condition and owner."))
    return actions


async def build_response_brief(workflow: Workflow, run_id: str, *, use_model: bool) -> ResponseBrief:
    snapshot = workflow.store.get_run(run_id)
    if snapshot is None:
        raise WorkflowError("missing_resource", "Run not found")
    run = RunRecord.model_validate(snapshot.state)
    if run.stage == RunStage.IMPORTED:
        raise WorkflowError("conflict", "Scan traffic before generating the incident response brief")
    topology = workflow.topology(run.topology_version)
    facts: list[BriefFact] = []
    gaps: list[str] = []

    def verified(reference: str | None, route_id: str, outcome: str) -> str | None:
        proof = workflow.store.get_evidence(run_id, reference) if reference else None
        if not proof or proof.get("passed") is not True or proof.get("evidence_ref") != reference:
            return None
        verdict = proof.get("receiver_verdict", {})
        expected = proof.get("expected", {})
        context = verdict.get("context", {})
        if (context.get("run_id") == run_id and context.get("topology_version") == run.topology_version
                and verdict.get("route_id") == route_id and verdict.get("outcome") == outcome
                and verdict.get("payload_digest") and verdict["payload_digest"] == expected.get("payload_digest")):
            return reference
        return None

    if run.incident:
        facts.append(BriefFact(kind="incident", observed_at=run.incident.timestamp,
                               description=f"Simulated incident {run.incident.type.value} on {run.incident.target_id}."))
    else:
        gaps.append("No simulated incident was declared. The scan can identify exposure, while incident cause and impact remain unconfirmed.")

    for finding in run.findings:
        observation = finding.observation
        if finding.observed_encryption == EncryptionType.PLAINTEXT:
            reference = verified(finding.evidence_ref, finding.route_id, "PLAINTEXT_CANARY")
            if reference and observation and observation.plaintext_canary_seen is True:
                facts.append(BriefFact(kind="exposure", description=f"Plaintext canary observed on {finding.route_id}.",
                                       evidence_ref=reference))
                continue
        elif finding.observed_encryption == EncryptionType.AES_256_GCM:
            reference = verified(finding.evidence_ref, finding.route_id, "ACCEPTED")
            if reference and observation and observation.payload_matches and observation.data_cipher == EncryptionType.AES_256_GCM:
                facts.append(BriefFact(kind="verified_delivery", description=f"Authenticated AES-256-GCM scan delivery on {finding.route_id}.",
                                       evidence_ref=reference))
                continue
        facts.append(BriefFact(kind="evidence_gap", description=f"Encryption could not be established from stored proof for {finding.route_id}."))
    if not run.findings:
        gaps.append("The scan recorded no baseline observations. Unprobed traffic has unknown encryption status.")

    recovery_proofs = {}
    for result in run.results:
        observation = result.observation
        if result.verdict == TestVerdict.FAIL:
            reference = result.evidence_ref if result.evidence_ref and workflow.store.get_evidence(run_id, result.evidence_ref) else None
            facts.append(BriefFact(kind="validation_failure", observed_at=result.completed_at, evidence_ref=reference,
                                   description=f"Recorded verification check failed for {result.test_name}."))
        if (result.verdict == TestVerdict.PASS and observation and observation.payload_matches
                and observation.data_cipher == EncryptionType.AES_256_GCM):
            reference = verified(result.evidence_ref, observation.route_id, "ACCEPTED")
            if reference:
                facts.append(BriefFact(kind="verified_delivery", observed_at=result.completed_at, evidence_ref=reference,
                                       description=f"Protected delivery verified for {result.test_name}."))
                if result.test_name == f"recovery:{observation.route_id}":
                    recovery_proofs[(observation.route_id, observation.key_source)] = reference

    allocations = {item.client_id: item for item in run.plan.allocations} if run.plan else {}
    restorations = {item.client_id: item for item in run.report.restorations} if run.report else {}
    route_owners = {route.id: route.client_id for route in topology.routes}
    rejected = {item.route_id: item.reason for item in run.plan.rejected_routes} if run.plan else {}
    services = []
    for client in sorted(topology.clients, key=lambda item: (-item.priority, item.rto_seconds, item.id)):
        allocation = allocations.get(client.id)
        restoration = restorations.get(client.id)
        reasons = sorted({reason for route_id, reason in rejected.items() if route_owners.get(route_id) == client.id})
        reference = recovery_proofs.get((allocation.route_id, allocation.key_source)) if allocation else None
        measured = restoration if reference and restoration and restoration.observed_restore_seconds is not None else None
        if measured:
            status = "restored"
        elif reference:
            status = "delivery_verified"
        elif allocation:
            status = "awaiting_validation"
        elif run.plan:
            status = "blocked"
            facts.append(BriefFact(kind="recovery_gap", description=f"No recovery allocation for {client.id} (priority {client.priority})."))
        else:
            status = "not_assessed"
        services.append(BriefService(
            client_id=client.id, priority=client.priority, status=status, reasons=reasons,
            route_id=allocation.route_id if allocation else None,
            key_source=allocation.key_source if allocation else None, evidence_ref=reference,
            rto_seconds=client.rto_seconds, observed_restore_seconds=measured.observed_restore_seconds if measured else None,
            sla_met=measured.sla_met if measured else None,
        ))

    if run.incident and run.plan is None:
        gaps.append("A recovery plan is still needed to assess which services can be restored.")
    if run.plan and run.report is None:
        gaps.append("The final recovery report is pending. An allocation or execution receipt alone does not prove restoration.")
    gaps.extend(run.report.limitations if run.report else [])

    actions = _playbook(facts, services, run.incident.type if run.incident else None)
    phases = {phase: index for index, phase in enumerate(("Triage", "Containment", "Mitigation", "Recovery", "Validation and handoff"))}
    actions.sort(key=lambda item: phases[item.phase])
    analysis = "playbook"
    model = (os.environ.get("VELARIS_SOC_MODEL") or os.environ.get("ORBITALSHIELD_SOC_MODEL", "")).strip()
    if use_model and model:
        review = {
            "incident_type": run.incident.type.value if run.incident else None,
            "facts": [{"number": index, "category": item.kind, "proof": bool(item.evidence_ref)}
                      for index, item in enumerate(facts[:100])],
            "services": [{"priority": item.priority, "status": item.status} for item in services[:100]],
            "actions": [{"id": item.id, "phase": item.phase, "owner": item.owner, "action": item.action} for item in actions],
        }
        try:
            selection = await _model_priorities(model, review)
            fact_order = {number: index for index, number in enumerate(selection.facts)}
            action_order = {identifier: index for index, identifier in enumerate(selection.actions)}
            if (not set(fact_order) <= set(range(len(review["facts"])))
                    or not set(action_order) <= {item.id for item in actions}
                    or len(fact_order) != len(selection.facts) or len(action_order) != len(selection.actions)):
                raise ValueError("Invalid priority references")
            facts = [fact for index, fact in sorted(enumerate(facts), key=lambda pair: fact_order.get(pair[0], len(fact_order)))]
            actions.sort(key=lambda item: (phases[item.phase], action_order.get(item.id, len(action_order))))
            analysis = "local_model_assisted"
        except (TimeoutError, httpx.HTTPError, TypeError, ValueError, KeyError):
            analysis = "model_unavailable"

    exposures = sum(fact.kind == "exposure" for fact in facts)
    restored = sum(service.status == "restored" for service in services)
    blocked = sum(service.status == "blocked" for service in services)
    return ResponseBrief(
        run_id=run_id, topology_version=run.topology_version, stage=run.stage,
        source_revision=snapshot.revision, generated_at=datetime.now(timezone.utc), analysis=analysis,
        summary=f"Synthetic lab run with {exposures} evidence-backed plaintext finding(s), "
                f"{restored} measured restoration(s), and {blocked} service(s) without a recovery allocation.",
        facts=facts, services=services, actions=actions, gaps=gaps,
    )

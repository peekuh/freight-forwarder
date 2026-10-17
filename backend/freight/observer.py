from django.db.models import Count, Max, Q

from orchestration.models import AgentSession, WorkItem

from .models import Event
from .services import iso


def _observer_work(run_id):
    return WorkItem.objects.filter(session__run_id=run_id).filter(
        Q(session__kind="orchestrator", event_id__isnull=False)
        | Q(session__kind="inquiry", payload__kind="orchestrator.notice")
    )


def orchestration_revision(run_id):
    frontier = _observer_work(run_id).aggregate(
        count=Count("id"), latest_id=Max("id"), updated_at=Max("updated_at"),
    )
    return f"{frontier['count']}:{frontier['latest_id'] or 0}:{iso(frontier['updated_at']) or ''}"


def _restrictions(entries):
    return {
        (entry["inquiryId"], entry.get("containerId")): {
            "inquiryId": entry["inquiryId"], "containerId": entry.get("containerId"),
            "action": entry["action"], "reason": entry["reason"],
            "revisitAt": entry.get("revisitAt"),
        }
        for entry in entries
    }


def _identity_order(identity):
    return identity[0], identity[1] or ""


def _event_at(event):
    return event.payload.get("at") if event is not None else None


def observer_snapshot(world):
    session = AgentSession.objects.filter(run_id=world.run_id, kind="orchestrator").first()
    items = list(
        _observer_work(world.run_id).exclude(status="cancelled")
        .exclude(session__status="cancelled").select_related("session")
    )
    event_ids = {item.event_id for item in items if item.event_id is not None}
    events = list(Event.objects.filter(run_id=world.run_id).filter(
        Q(id__in=event_ids) | Q(kind="policy.published")
    ).order_by("created_at", "id"))
    events_by_id = {event.id: event for event in events}
    signals = []
    for item in items:
        event = events_by_id.get(item.event_id)
        common = {"at": _event_at(event), "observedAt": iso(item.created_at), "status": item.status}
        if item.session.kind == "orchestrator":
            if event is None:
                continue
            signals.append({
                **common, "id": f"inbound:{item.id}", "kind": "event_received",
                "eventKind": event.kind, "inquiryId": event.inquiry_id,
            })
        else:
            # A stale originating event cannot turn a notice into current-run traffic.
            if item.event_id is not None and event is None:
                continue
            signals.append({
                **common, "id": f"notice:{item.id}", "kind": "notice_sent",
                "inquiryId": item.session.inquiry_id, "instruction": item.payload["instruction"],
            })
    previous = {}
    for event in events:
        if event.kind != "policy.published":
            continue
        current = _restrictions(event.payload.get("restrictions", []))
        changes = []
        for identity in sorted(current.keys() | previous.keys(), key=_identity_order):
            entry = current.get(identity)
            if entry == previous.get(identity):
                continue
            changes.append({
                "inquiryId": identity[0], "containerId": identity[1],
                "action": entry["action"] if entry else "cleared",
            })
        signals.append({
            "id": f"policy:{event.id}", "kind": "policy_published",
            "at": _event_at(event), "observedAt": iso(event.created_at), "changes": changes,
        })
        previous = current
    signals.sort(key=lambda signal: (signal["observedAt"], signal["id"]))
    current = _restrictions(world.policy.get("restrictions", []))
    return {
        "status": session.status if session else "not_started",
        "waitingReason": session.waiting_reason or None if session else None,
        "restrictions": [
            {key: entry[key] for key in ("inquiryId", "containerId", "action", "reason")}
            for _, entry in sorted(current.items(), key=lambda pair: _identity_order(pair[0]))
        ],
        "signals": signals,
    }

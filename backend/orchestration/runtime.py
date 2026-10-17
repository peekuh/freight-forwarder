"""Durable delivery and status metadata; business relevance belongs to the allocator."""

import json
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import Max
from django.utils import timezone
from langchain_core.messages import HumanMessage

from core.errors import DomainError
from orchestration.models import AgentSession, WorkItem


ALLOCATION_EVENTS = frozenset({
    "message.received", "inquiry.updated", "proposal.updated", "fulfilment.updated",
    "container.schedule_updated", "reservation.created", "reservation.released",
    "reservation.expired", "booking.confirmed", "booking.cancelled", "clock.advanced",
    "world.reset", "world.routes_updated", "world.policy_migrated", "quote.sent",
})


def runtime_status():
    from freight.models import World

    model = settings.LLM_MODEL
    run_id = World.objects.filter(pk=1).values_list("run_id", flat=True).first()
    sessions = AgentSession.objects.filter(run_id=run_id)
    heartbeat = sessions.filter(kind=AgentSession.Kind.ORCHESTRATOR).values_list("heartbeat_at", flat=True).first()
    error = sessions.exclude(last_error="").order_by("-updated_at").values_list("last_error", flat=True).first()
    return {
        "configured": bool(getattr(settings, "OPENAI_API_KEY", "")),
        "workerOnline": bool(heartbeat and heartbeat > timezone.now() - timedelta(seconds=30)),
        "model": model,
        "lastError": error or None,
    }


def session_for(run_id, inquiry_id=None):
    kind = AgentSession.Kind.INQUIRY if inquiry_id else AgentSession.Kind.ORCHESTRATOR
    session, _ = AgentSession.objects.get_or_create(run_id=run_id, kind=kind, inquiry_id=inquiry_id)
    return session


def check_run(run_id):
    from freight.models import World

    if not World.objects.filter(pk=1, run_id=run_id).exists():
        raise DomainError("stale_run", "This agent invocation belongs to a previous world run.")


def dispatch_events(batch_size=100):
    """Commit all recipient inbox rows before acknowledging an outbox event."""
    from freight.models import Event, World

    with transaction.atomic():
        world = World.objects.select_for_update().get(pk=1)
        # Reset invalidates both the durable inbox and any late graph completions.
        AgentSession.objects.exclude(run_id=world.run_id).exclude(status=AgentSession.Status.CANCELLED).update(
            status=AgentSession.Status.CANCELLED, heartbeat_at=None, updated_at=timezone.now(),
        )
        WorkItem.objects.exclude(session__run_id=world.run_id).filter(status__in=["queued", "running"]).update(
            status=WorkItem.Status.CANCELLED, updated_at=timezone.now(),
        )
        events = list(Event.objects.select_for_update().filter(dispatched_at__isnull=True).order_by("id")[:batch_size])
        for event in events:
            if event.run_id == world.run_id and event.kind in ALLOCATION_EVENTS:
                payload = {"eventId": str(event.id), "kind": event.kind, "inquiryId": event.inquiry_id, "payload": event.payload}
                allocator = session_for(world.run_id)
                WorkItem.objects.get_or_create(
                    deduplication_key=f"{world.run_id}:event:{event.id}:orchestrator",
                    defaults={"session": allocator, "event_id": event.id, "payload": payload},
                )
                if event.kind == "message.received" and event.inquiry_id:
                    handler = session_for(world.run_id, event.inquiry_id)
                    WorkItem.objects.get_or_create(
                        deduplication_key=f"{world.run_id}:event:{event.id}:inquiry",
                        defaults={"session": handler, "event_id": event.id, "payload": payload},
                    )
            event.dispatched_at = timezone.now()
            event.save(update_fields=["dispatched_at", "updated_at"])
        return len(events)


def notify_inquiry(run_id, inquiry_id, instruction, deduplication_key, event_id=None):
    from freight.models import Inquiry, World

    with transaction.atomic():
        world = World.objects.select_for_update().get(pk=1)
        if world.run_id != run_id:
            raise DomainError("stale_run", "This notification belongs to a previous run.")
        if not isinstance(instruction, str) or not instruction.strip():
            raise DomainError("invalid_instruction", "An enquiry notice needs an actionable operational instruction.", status=400)
        if not Inquiry.objects.filter(pk=inquiry_id, run_id=run_id).exists():
            raise DomainError("inquiry_not_found", "The addressed enquiry does not exist.", status=404)
        session = session_for(run_id, inquiry_id)
        item, created = WorkItem.objects.get_or_create(
            deduplication_key=deduplication_key,
            defaults={"session": session, "event_id": event_id, "payload": {"kind": "orchestrator.notice", "instruction": instruction.strip()}},
        )
        return {"ok": True, "workId": str(item.id), "inquiryId": inquiry_id, "queued": created, "instruction": instruction.strip()}


def _notice_log(session):
    return WorkItem.objects.select_related("session").filter(
        session=session, session__run_id=session.run_id, payload__kind="orchestrator.notice",
    ).exclude(status=WorkItem.Status.CANCELLED)


def notice_frontier(session):
    """Caller holds World, as every production notice writer does."""
    return _notice_log(session).aggregate(value=Max("id"))["value"] or 0


def addressed_notices(session, after_id=0):
    """Read safe addressed work without acknowledging its delivery lifecycle."""
    return list(_notice_log(session).filter(id__gt=after_id).order_by("id")), notice_frontier(session)


def model_delivery(item):
    if item.payload.get("kind") == "world.reset":
        return {
            "kind": "world.reset",
            "eventId": str(item.event_id) if item.event_id is not None else None,
            "inquiryId": item.session.inquiry_id,
            "payload": {key: value for key, value in item.payload.get("payload", {}).items()
                if key in ("runId", "at", "revision", "allocationRevision")},
        }
    if item.session.kind == AgentSession.Kind.INQUIRY:
        instruction = item.payload.get("instruction") if item.payload.get("kind") == "orchestrator.notice" else None
        return {
            "kind": item.payload.get("kind", "business.update"),
            "eventId": str(item.event_id) if item.event_id is not None else None,
            "inquiryId": item.session.inquiry_id,
            "instruction": instruction or (
                "An update is addressed to this enquiry. Read current own requirements, "
                "transcript, evidence and applicable operational restrictions. You own ordinary "
                "quote and hold judgment without orchestrator approval. A notice never grants "
                "capacity or overrides domain checks."
            ),
        }
    return item.payload


def delivery_message(item):
    return HumanMessage(
        id=f"work-{item.id}",
        content="A durable business delivery arrived. Read fresh context and act only on current facts.\n" + json.dumps(model_delivery(item)),
    )


def heartbeat(run_id):
    from freight.models import World

    now = timezone.now()
    if not World.objects.filter(pk=1, run_id=run_id).exists():
        return False
    allocator = session_for(run_id)
    AgentSession.objects.filter(pk=allocator.pk, run_id=run_id).update(heartbeat_at=now)
    AgentSession.objects.filter(run_id=run_id, status="working").update(heartbeat_at=now)
    return True


def recover_work(run_id, retry_errors=False):
    """Called only while holding the exclusive PostgreSQL worker-process lock."""
    with transaction.atomic():
        AgentSession.objects.filter(run_id=run_id, status="working").update(status="idle", updated_at=timezone.now())
        statuses = [WorkItem.Status.RUNNING]
        if retry_errors:
            statuses.append(WorkItem.Status.ERROR)
        return WorkItem.objects.filter(session__run_id=run_id, status__in=statuses).update(status="queued", updated_at=timezone.now())


def claim_work(run_id):
    """One active item per session; model calls occur after this transaction ends."""
    with transaction.atomic():
        item = WorkItem.objects.select_for_update(skip_locked=True).select_related("session").filter(
            session__run_id=run_id, status="queued",
        ).exclude(session__status__in=["working", "cancelled"]).order_by("id").first()
        if item is None:
            return None
        session = AgentSession.objects.select_for_update().get(pk=item.session_id)
        if session.status in {"working", "cancelled"}:
            return None
        item.status = WorkItem.Status.RUNNING
        item.save(update_fields=["status", "updated_at"])
        session.status = AgentSession.Status.WORKING
        session.waiting_reason = ""
        session.last_error = ""
        session.heartbeat_at = timezone.now()
        session.save(update_fields=["status", "waiting_reason", "last_error", "heartbeat_at", "updated_at"])
        item.session = session
        return item


def finish_work(item, waiting_reason="", error="", stale=False):
    from freight.models import World

    with transaction.atomic():
        world = World.objects.select_for_update().get(pk=1)
        stale = stale or world.run_id != item.session.run_id
        WorkItem.objects.filter(pk=item.pk).update(
            status="cancelled" if stale else "error" if error else "done", updated_at=timezone.now(),
        )
        AgentSession.objects.filter(pk=item.session_id).update(
            status="cancelled" if stale else "error" if error else "waiting" if waiting_reason else "idle",
            waiting_reason="" if stale else waiting_reason,
            last_error="" if stale else error,
            updated_at=timezone.now(),
        )

"""Authoritative freight transitions. Every write serializes on the singleton World."""

import hashlib
import json
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from django.db import transaction
from django.db.models import Max, Q, Sum
from django.utils import timezone as django_timezone

from core.errors import DomainError
from .models import (
    Activity, Booking, Chat, CommandReceipt, ContainerDeparture, Event,
    FulfilmentEstimate, Inquiry, Message, Proposal, Quote, Reservation, World,
)

SCENARIOS = ("competition", "recovery", "booked", "collection-delay")
REFERENCE_RATE = 12500
MIN_CONTRIBUTION = 10000
INQUIRY_POLICY_REASONS = {
    "allow": "Reservation may be attempted for this enquiry, subject to current availability and domain checks.",
    "wait": "Reservation is not currently authorized for this enquiry.",
    "needs_evidence": "Shipment or collection evidence needs review before a new reservation.",
}


def iso(value):
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z") if value else None


def _endpoint(value):
    """Exact directional matching without a location registry or inferred lane."""
    return " ".join((value or "").split()).casefold()


def _matching_lane(inquiry, origin, destination):
    return bool(_endpoint(inquiry.origin) and _endpoint(inquiry.destination)) and (
        _endpoint(inquiry.origin) == _endpoint(origin)
        and _endpoint(inquiry.destination) == _endpoint(destination)
    )


def _matching_departures(world, inquiry):
    return [
        container for container in ContainerDeparture.objects.filter(run_id=world.run_id).order_by("id")
        if _matching_lane(inquiry, container.origin, container.destination)
    ]


def _uuid(value, name):
    try:
        return uuid.UUID(str(value))
    except (ValueError, TypeError, AttributeError):
        raise DomainError("invalid_input", f"{name} must be a UUID.", 400)


def _date(value, name):
    if value is None:
        return None
    try:
        result = value if isinstance(value, datetime) else datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (ValueError, TypeError):
        raise DomainError("invalid_input", f"{name} must be an ISO timestamp.", 400)
    if result.tzinfo is None or result.utcoffset() is None:
        raise DomainError("invalid_input", f"{name} must include a timezone.", 400)
    return result.astimezone(timezone.utc)


def _volume(value):
    if value is None:
        return None
    try:
        result = Decimal(str(value))
    except InvalidOperation:
        raise DomainError("invalid_input", "Volume must be a positive decimal.", 400)
    if not result.is_finite() or result <= 0 or result >= Decimal("1000000000") or result != result.quantize(Decimal(".001")):
        raise DomainError("invalid_input", "Volume must be positive with at most three decimal places.", 400)
    return result


def _money(value, name):
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 9223372036854775807:
        raise DomainError("invalid_input", f"{name} must be non-negative integer cents.", 400)
    return value


def get_world():
    try:
        return World.objects.get(pk=1)
    except World.DoesNotExist:
        raise DomainError("world_unavailable", "Run seed_demo to initialize the demo.", 503)


def _lock_world(run_id):
    try:
        world = World.objects.select_for_update().get(pk=1)
    except World.DoesNotExist:
        raise DomainError("world_unavailable", "Run seed_demo to initialize the demo.", 503)
    if world.run_id != _uuid(run_id, "runId"):
        raise DomainError("stale_run", "This work belongs to a previous demo run.")
    return world


def _get(model, world, entity_id):
    try:
        return model.objects.get(pk=entity_id, run_id=world.run_id)
    except model.DoesNotExist:
        raise DomainError("not_found", f"{model.__name__} {entity_id} was not found.", 404)


def _change(world, kind, inquiry_id=None, payload=None, review=False):
    world.revision += 1
    if review:
        world.allocation_revision += 1
        world.review_required = True
    world.save(update_fields=["revision", "allocation_revision", "review_required", "now", "policy", "updated_at"])
    return Event.objects.create(
        run_id=world.run_id, kind=kind, inquiry_id=inquiry_id,
        payload={**(payload or {}), "at": iso(world.now), "revision": world.revision, "allocationRevision": world.allocation_revision},
    )


def _activity(world, title, detail, inquiry_id=None, container_id=None, kind="action", source="agent", evidence=None):
    return Activity.objects.create(
        run_id=world.run_id, at=world.now, inquiry_id=inquiry_id, container_id=container_id,
        kind=kind, title=title, detail=detail, source=source, evidence=evidence or {},
    )


def _message(world, inquiry, text, source="agent", quote=None, reservation=None):
    sequence = (Message.objects.filter(chat=inquiry.chat).aggregate(value=Max("sequence"))["value"] or 0) + 1
    return Message.objects.create(
        run_id=world.run_id, chat=inquiry.chat, sender="forwarder", text=text, received_at=world.now,
        sequence=sequence, processed=True, processed_at=world.now, interpretation="acknowledgement",
        source=source, quote=quote, reservation=reservation,
    )


def _command(run_id, command_id, operation, arguments):
    """A retry of reset can retrieve its receipt even after the run changed."""
    run = _uuid(run_id, "runId")
    command = _uuid(command_id, "commandId")
    world = World.objects.select_for_update().filter(pk=1).first()
    if world is None:
        raise DomainError("world_unavailable", "Run seed_demo to initialize the demo.", 503)
    fingerprint = hashlib.sha256(json.dumps(arguments, sort_keys=True, default=str, separators=(",", ":")).encode()).hexdigest()
    previous = CommandReceipt.objects.filter(run_id=run, command_id=command).first()
    if previous:
        if previous.operation != operation or previous.fingerprint != fingerprint:
            raise DomainError("command_conflict", "This commandId was already used for different input.")
        return world, previous.result, (run, command, operation, fingerprint)
    if world.run_id != run:
        raise DomainError("stale_run", "This command belongs to a previous demo run.")
    return world, None, (run, command, operation, fingerprint)


def _save_receipt(key, result):
    run, command, operation, fingerprint = key
    CommandReceipt.objects.create(run_id=run, command_id=command, operation=operation, fingerprint=fingerprint, result=result)
    return result


def _action(world, message, entity_id=None):
    result = {"ok": True, "message": message, "runId": str(world.run_id), "revision": world.revision}
    if entity_id is not None:
        result["entityId"] = str(entity_id)
    return result


def _capacity(container):
    booked = container.bookings.filter(status="confirmed").aggregate(value=Sum("volume"))["value"] or Decimal(0)
    # A pre-expiry raw receipt protects an overdue hold until interpretation completes.
    reserved = container.reservations.filter(status="active").aggregate(value=Sum("volume"))["value"] or Decimal(0)
    return booked, reserved, container.capacity - booked - reserved


def _pending(inquiry):
    return Message.objects.filter(chat=inquiry.chat, sender="shipper", processed=False)


def _expire_holds(world):
    expired = []
    for reservation in Reservation.objects.filter(run_id=world.run_id, status="active", expires_at__lte=world.now).select_related("inquiry", "quote"):
        timely_input = Message.objects.filter(chat=reservation.inquiry.chat, sender="shipper", received_at__lt=reservation.expires_at).filter(
            Q(processed=False, received_at__gte=reservation.held_at)
            | Q(interpretation="quote_acceptance", quote_id=reservation.quote_id, received_at__gte=reservation.quote.issued_at)
        )
        if timely_input.exists():
            continue
        reservation.status = "expired"
        reservation.status_changed_at = world.now
        reservation.save(update_fields=["status", "status_changed_at", "updated_at"])
        inquiry = reservation.inquiry
        if inquiry.status == "reserved":
            inquiry.status = "waitlisted" if inquiry.waitlist_opt_in else "quoted"
            inquiry.save(update_fields=["status", "updated_at"])
        _message(world, inquiry, f"Reservation {reservation.id} expired at {iso(reservation.expires_at)}. No space is now held; quote {reservation.quote_id} remains subject to its validity and availability.", source="system", quote=reservation.quote, reservation=reservation)
        _activity(world, "Reservation expired", f"Hold {reservation.id} released {reservation.volume} m³.", inquiry.id, reservation.container_id, source="system")
        _change(world, "reservation.expired", inquiry.id, {"reservationId": reservation.id, "containerId": reservation.container_id}, review=True)
        expired.append(reservation.id)
    return expired


@transaction.atomic
def create_chat(run_id, command_id, shipper=None):
    world, prior, key = _command(run_id, command_id, "chat.create", {"shipper": shipper})
    if prior is not None:
        return prior
    name = (shipper or "").strip()
    if not name:
        number = Chat.objects.filter(run_id=world.run_id).count() + 1
        name = f"Shipper {number}"
        while Chat.objects.filter(run_id=world.run_id, shipper=name).exists():
            number += 1
            name = f"Shipper {number}"
    if len(name) > 160:
        raise DomainError("invalid_input", "Shipper name is too long.", 400)
    chat = Chat.objects.create(run_id=world.run_id, shipper=name)
    _change(world, "chat.created", payload={"chatId": chat.id})
    return _save_receipt(key, _action(world, "Chat created.", chat.id))


@transaction.atomic
def receive_message(run_id, chat_id, text, command_id):
    world, prior, key = _command(run_id, command_id, "message.receive", {"chatId": chat_id, "text": text})
    if prior is not None:
        return prior
    if not isinstance(text, str) or not text.strip() or len(text) > 20000:
        raise DomainError("invalid_input", "Message must contain 1–20000 characters.", 400)
    chat = _get(Chat, world, chat_id)
    inquiry, _ = Inquiry.objects.get_or_create(chat=chat, defaults={"run_id": world.run_id})
    if inquiry.status == "closed":
        raise DomainError("inquiry_closed", "This enquiry is closed; start a new chat.")
    sequence = (chat.messages.aggregate(value=Max("sequence"))["value"] or 0) + 1
    hold = inquiry.reservations.filter(status="active").first()
    current_quote = hold.quote if hold else inquiry.quotes.filter(status="sent").order_by("-issued_at", "-created_at").first()
    message = Message.objects.create(run_id=world.run_id, chat=chat, sender="shipper", text=text.strip(), received_at=world.now, sequence=sequence, reservation=hold, quote=current_quote)
    _change(world, "message.received", inquiry.id, {"messageId": message.id, "chatId": chat.id, "sequence": sequence, "receivedAt": iso(message.received_at)}, review=True)
    _activity(world, "Customer input received", "Persisted raw input; allocation review cannot skip it before interpretation.", inquiry.id, kind="evidence", source="system", evidence={"messageId": message.id})
    return _save_receipt(key, _action(world, "Message received; the enquiry agent will process it.", message.id))


@transaction.atomic
def update_requirements(run_id, inquiry_id, message_ids, changes, summary, interpretation="requirements"):
    world = _lock_world(run_id)
    inquiry = _get(Inquiry, world, inquiry_id)
    fields = {"volume": "volume", "origin": "origin", "destination": "destination", "pickupZone": "pickup_zone", "cargoReadyAt": "cargo_ready_at", "latestDeliveryAt": "latest_delivery_at", "responseDueAt": "response_due_at", "budgetMinor": "budget_minor", "waitlistOptIn": "waitlist_opt_in", "status": "status"}
    if not isinstance(changes, dict) or set(changes) - fields.keys():
        raise DomainError("invalid_input", "Unsupported requirement field.", 400)
    if interpretation not in ("requirements", "quote_acceptance") or (interpretation == "quote_acceptance" and changes):
        raise DomainError("invalid_input", "Quote acceptance classification must leave the quoted requirements unchanged.", 400)
    ids = list(dict.fromkeys(str(value) for value in message_ids))
    if not ids:
        raise DomainError("missing_evidence", "Requirement interpretation must cite customer message IDs.", 400)
    messages = list(Message.objects.filter(run_id=world.run_id, chat=inquiry.chat, id__in=ids, sender="shipper"))
    if len(messages) != len(ids):
        raise DomainError("invalid_evidence", "Only this customer's messages can support requirements.")
    if interpretation == "quote_acceptance":
        if any(message.quote_id is None or message.reservation_id is not None for message in messages):
            raise DomainError("invalid_evidence", "Unreserved-quote acceptance must cite messages received against an issued quote without an existing hold.")
        if len({message.quote_id for message in messages}) != 1:
            raise DomainError("invalid_evidence", "Each quote acceptance classification must name one quote's original source.")
    if all(message.processed for message in messages):
        return {"inquiryId": inquiry.id, "revision": inquiry.revision, "changed": False, "processedMessageIds": ids}
    if any(message.processed for message in messages):
        raise DomainError("already_processed", "Do not combine resolved and pending source messages.")
    material = []
    for name, value in changes.items():
        field = fields[name]
        if name == "volume":
            value = _volume(value)
        elif name in ("origin", "destination"):
            if value is None:
                value = ""
            elif not isinstance(value, str) or not value.strip() or len(value) > 120:
                raise DomainError("invalid_input", f"{name} must be nonempty text or null.", 400)
            else:
                value = " ".join(value.split())
        elif name.endswith("At"):
            value = _date(value, name)
        elif name == "budgetMinor":
            value = _money(value, name)
        elif name == "waitlistOptIn":
            if not isinstance(value, bool):
                raise DomainError("invalid_input", "waitlistOptIn must be boolean.", 400)
        elif name == "status":
            if value not in ("open", "waitlisted", "closed"):
                raise DomainError("invalid_input", "Interpretation may set only open, waitlisted, or closed.", 400)
            if inquiry.status in ("reserved", "booked") and value != inquiry.status:
                raise DomainError("commitment_exists", "Use the explicit decline or cancellation transition for an existing commitment.")
            if value == "waitlisted" and not changes.get("waitlistOptIn", inquiry.waitlist_opt_in):
                raise DomainError("missing_consent", "Waitlisting requires the customer's consent.")
        else:
            if not isinstance(value, str) or len(value) > (40 if name == "pickupZone" else 120):
                raise DomainError("invalid_input", f"Invalid {name}.", 400)
        if getattr(inquiry, field) != value:
            setattr(inquiry, field, value)
            material.append(name)
    if material:
        inquiry.revision += 1
        if inquiry.status == "closed":
            inquiry.closed_reason = "customer_withdrawal"
    inquiry.summary = str(summary).strip()
    inquiry.save()
    resolved_as = "quote_acceptance" if interpretation == "quote_acceptance" else "requirements" if material else "acknowledgement"
    Message.objects.filter(id__in=ids).update(processed=True, processed_at=world.now, interpretation=resolved_as, updated_at=django_timezone.now())
    _activity(world, "Requirements updated" if material else "Input interpreted", inquiry.summary or "Customer input acknowledged without changing commercial requirements.", inquiry.id, kind="evidence", evidence={"messageIds": ids, "inquiryRevision": inquiry.revision, "changedFields": material})
    # Resolving raw input changes the reviewed evidence even when its interpretation is no-change.
    _change(world, "inquiry.updated", inquiry.id, {"messageIds": ids, "inquiryRevision": inquiry.revision, "changedFields": material}, review=True)
    _expire_holds(world)
    return {"inquiryId": inquiry.id, "revision": inquiry.revision, "changed": bool(material), "processedMessageIds": ids}


def estimate_dict(estimate):
    return {
        "id": estimate.id, "inquiryId": estimate.inquiry_id, "containerId": estimate.container_id,
        "status": estimate.status, "warehouseArrivalAt": iso(estimate.warehouse_arrival_at),
        "confirmByAt": iso(estimate.confirm_by_at), "collectionMinor": estimate.collection_minor,
        "handlingMinor": estimate.handling_minor, "otherMinor": estimate.other_minor,
        "revision": estimate.revision, "inquiryRevision": estimate.inquiry_revision,
        "containerRevision": estimate.container_revision, "observedAt": iso(estimate.observed_at),
        "sourceEventIds": estimate.source_event_ids, "history": estimate.history,
    }


def proposal_dict(proposal):
    return {
        "id": proposal.id, "inquiryId": proposal.inquiry_id, "containerId": proposal.container_id,
        "feasible": proposal.feasible, "complete": proposal.complete, "reasons": proposal.reasons,
        "priceMinor": proposal.price_minor, "costMinor": proposal.cost_minor,
        "contributionMinor": proposal.contribution_minor, "summary": proposal.summary,
        "inquiryRevision": proposal.inquiry_revision, "containerRevision": proposal.container_revision,
        "estimateId": proposal.estimate_id, "estimateRevision": proposal.estimate_revision,
        "revision": proposal.revision,
    }


@transaction.atomic
def ensure_estimates(run_id, inquiry_id):
    world = _lock_world(run_id)
    inquiry = _get(Inquiry, world, inquiry_id)
    containers = _matching_departures(world, inquiry)
    result = []
    for container in containers:
        estimate = FulfilmentEstimate.objects.filter(inquiry=inquiry, container=container).first()
        if estimate and estimate.inquiry_revision == inquiry.revision and estimate.container_revision == container.revision:
            result.append(estimate_dict(estimate))
            continue
        # The seeded provider is evidence, not a decision engine. Missing cargo readiness stays unknown.
        arrival = None
        if inquiry.cargo_ready_at:
            service_day = container.cutoff_at.replace(hour=14, minute=0, second=0, microsecond=0)
            arrival = max(service_day, inquiry.cargo_ready_at + timedelta(hours=5))
        confirm_by = container.cutoff_at.replace(hour=11, minute=30, second=0, microsecond=0)
        status = "provisional" if arrival is None or inquiry.volume is None else "confirmed"
        if inquiry.pickup_zone not in world.provider_config.get("pickupZones", {"Z1": 25000}):
            status = "unavailable"
        collection = world.provider_config.get("pickupZones", {"Z1": 25000}).get(inquiry.pickup_zone)
        handling = int((inquiry.volume * Decimal("2500")).quantize(Decimal(1), rounding=ROUND_HALF_UP)) if inquiry.volume is not None else None
        history = estimate.history + [estimate_dict(estimate) | {"history": []}] if estimate else []
        values = {
            "run_id": world.run_id, "inquiry_revision": inquiry.revision,
            "container_revision": container.revision, "warehouse_arrival_at": arrival,
            "confirm_by_at": confirm_by, "collection_minor": collection,
            "handling_minor": handling, "other_minor": 0, "status": status,
            "observed_at": world.now, "history": history,
        }
        overrides = world.provider_config.get("estimateOverrides", {}).get(f"{inquiry.id}:{container.id}", {})
        for name, value in overrides.items():
            values[name] = _date(value, name) if name.endswith("_at") else value
        if estimate:
            values["revision"] = estimate.revision + 1
            for field, value in values.items():
                setattr(estimate, field, value)
            estimate.save()
        else:
            estimate = FulfilmentEstimate.objects.create(inquiry=inquiry, container=container, **values)
        event = _change(world, "fulfilment.updated", inquiry.id, {"estimateId": estimate.id, "estimateRevision": estimate.revision, "containerId": container.id, "source": "seeded-provider"}, review=True)
        prior_sources = estimate.source_event_ids if overrides else []
        estimate.source_event_ids = list(dict.fromkeys([*prior_sources, event.id]))
        estimate.save(update_fields=["source_event_ids", "updated_at"])
        _activity(world, "Collection evidence received", f"{container.id}: {estimate.status} evidence; warehouse arrival {iso(estimate.warehouse_arrival_at) or 'unknown'}, confirm by {iso(estimate.confirm_by_at)}.", inquiry.id, container.id, kind="evidence", source="system", evidence={"estimateId": estimate.id, "revision": estimate.revision, "eventId": event.id})
        result.append(estimate_dict(estimate))
    return result


def _assessment(world, inquiry, container, estimate, price_minor=None):
    reasons = []
    complete = True
    if inquiry.volume is None:
        reasons.append("Customer shipment volume is unknown.")
        complete = False
    if not _endpoint(inquiry.origin) or not _endpoint(inquiry.destination):
        reasons.append("Customer origin and destination are required.")
        complete = False
    elif not _matching_lane(inquiry, container.origin, container.destination):
        reasons.append("The requested origin and destination are unsupported for this departure.")
    if inquiry.cargo_ready_at is None:
        reasons.append("Customer cargo-ready time is unknown.")
        complete = False
    if inquiry.latest_delivery_at is None:
        reasons.append("Customer delivery deadline is unknown.")
        complete = False
    if inquiry.status == "closed":
        reasons.append("The enquiry is closed.")
    if container.status != "open" or world.now >= container.cutoff_at:
        reasons.append("The container warehouse cutoff is closed.")
    if inquiry.latest_delivery_at and container.arrival_at > inquiry.latest_delivery_at:
        reasons.append("Destination warehouse arrival misses the customer deadline.")
    cost = None
    if estimate is None:
        reasons.append("No collection evidence is available.")
        complete = False
    else:
        if estimate.inquiry_revision != inquiry.revision or estimate.container_revision != container.revision:
            reasons.append("Collection evidence is stale.")
        if estimate.status == "unavailable":
            reasons.append("The collection provider cannot fulfil this shipment.")
        if estimate.warehouse_arrival_at is None or estimate.confirm_by_at is None:
            reasons.append("Collection timing evidence is incomplete.")
            complete = False
        elif estimate.warehouse_arrival_at > container.cutoff_at:
            reasons.append("Collection reaches the warehouse after cutoff.")
        if estimate.warehouse_arrival_at and inquiry.cargo_ready_at and estimate.warehouse_arrival_at < inquiry.cargo_ready_at:
            reasons.append("Collection evidence precedes customer cargo readiness.")
        if estimate.confirm_by_at and estimate.confirm_by_at <= world.now:
            reasons.append("The provider confirmation deadline has elapsed.")
        costs = (estimate.collection_minor, estimate.handling_minor, estimate.other_minor)
        if any(value is None for value in costs):
            reasons.append("Incremental cost evidence is incomplete.")
            complete = False
        else:
            cost = sum(costs)
    price = _money(price_minor, "priceMinor") if price_minor is not None else None
    if price is None and cost is not None and inquiry.volume is not None:
        reference = int((inquiry.volume * Decimal(REFERENCE_RATE)).quantize(Decimal(1), rounding=ROUND_HALF_UP))
        price = max(reference, cost + MIN_CONTRIBUTION)
        if inquiry.budget_minor is not None:
            price = min(price, inquiry.budget_minor)
    contribution = price - cost if price is not None and cost is not None else None
    if contribution is not None and contribution < MIN_CONTRIBUTION:
        reasons.append("The stated budget or price cannot meet minimum contribution.")
    if price is not None and inquiry.budget_minor is not None and price > inquiry.budget_minor:
        reasons.append("The offer exceeds the customer's declared budget.")
    if inquiry.response_due_at and world.now >= inquiry.response_due_at:
        # This deadline is for receiving an offer, not accepting it. Only a
        # timely, still-valid quote of these same fresh terms satisfies it.
        timely_quote = estimate is not None and price is not None and Quote.objects.filter(
            inquiry=inquiry, container=container, status="sent",
            inquiry_revision=inquiry.revision, container_revision=container.revision,
            estimate=estimate, estimate_revision=estimate.revision,
            volume=inquiry.volume, price_minor=price,
            issued_at__lt=inquiry.response_due_at, valid_until__gt=world.now,
        ).exists()
        if not timely_quote:
            reasons.append("The customer's offer-response deadline elapsed without a matching usable quote.")
    return {"complete": complete, "feasible": complete and not reasons, "reasons": reasons, "price_minor": price, "cost_minor": cost, "contribution_minor": contribution}


@transaction.atomic
def record_proposal(run_id, inquiry_id, container_id, price_minor=None, summary=""):
    world = _lock_world(run_id)
    inquiry = _get(Inquiry, world, inquiry_id)
    container = _get(ContainerDeparture, world, container_id)
    estimate = FulfilmentEstimate.objects.filter(inquiry=inquiry, container=container).first()
    values = _assessment(world, inquiry, container, estimate, price_minor)
    values.update(inquiry_revision=inquiry.revision, container_revision=container.revision, estimate_revision=estimate.revision if estimate else None, estimate=estimate)
    proposal = Proposal.objects.filter(inquiry=inquiry, container=container).first()
    changed = proposal is None or any(getattr(proposal, field) != value for field, value in values.items())
    if proposal is None:
        proposal = Proposal.objects.create(run_id=world.run_id, inquiry=inquiry, container=container, summary=summary, **values)
    elif changed:
        for field, value in values.items():
            setattr(proposal, field, value)
        proposal.revision += 1
        proposal.summary = summary
        proposal.save()
    if changed:
        _activity(world, "Candidate proposal updated", summary or "; ".join(proposal.reasons) or f"{container.id}: contribution ${proposal.contribution_minor / 100:.2f}.", inquiry.id, container.id, kind="decision", evidence={"proposalId": proposal.id, "revision": proposal.revision, "estimateRevision": proposal.estimate_revision})
        _change(world, "proposal.updated", inquiry.id, {"proposalId": proposal.id, "containerId": container.id, "proposalRevision": proposal.revision}, review=True)
    return proposal_dict(proposal)


@transaction.atomic
def prepare_options(run_id, inquiry_id):
    """Refresh evidence and all matching assessments without selecting an allocation."""
    _lock_world(run_id)
    estimates = ensure_estimates(run_id, inquiry_id)
    proposals = [
        record_proposal(run_id, inquiry_id, estimate["containerId"])
        for estimate in estimates
    ]
    return {"estimates": estimates, "proposals": proposals}


def _current_proposal(world, inquiry, container):
    proposal = Proposal.objects.filter(inquiry=inquiry, container=container).select_related("estimate").first()
    if proposal is None:
        raise DomainError("missing_proposal", "Record a current evidence-backed proposal before offering this departure.")
    estimate = proposal.estimate
    if (
        proposal.inquiry_revision != inquiry.revision
        or proposal.container_revision != container.revision
        or proposal.estimate_revision != (estimate.revision if estimate else None)
        or (estimate is not None and (
            estimate.inquiry_revision != inquiry.revision or estimate.container_revision != container.revision
        ))
    ):
        raise DomainError("stale_proposal", "The proposal must be refreshed for the current requirements and evidence.")
    current = _assessment(world, inquiry, container, estimate, proposal.price_minor)
    if not current["feasible"]:
        raise DomainError("infeasible_proposal", "; ".join(current["reasons"]))
    return proposal


def quote_dict(quote):
    return {
        "id": quote.id, "inquiryId": quote.inquiry_id, "chatId": quote.inquiry.chat_id,
        "shipper": quote.inquiry.chat.shipper, "containerId": quote.container_id,
        "origin": quote.terms["origin"], "destination": quote.terms["destination"],
        "volume": float(quote.volume), "priceMinor": quote.price_minor, "issuedAt": iso(quote.issued_at),
        "validUntil": iso(quote.valid_until), "departureAt": quote.terms["departureAt"],
        "arrivalAt": quote.terms["arrivalAt"], "status": quote.status,
        "terms": quote.terms, "estimateId": quote.estimate_id, "estimateRevision": quote.estimate_revision,
    }


def _agent_quote(quote):
    terms = quote["terms"]
    if "provenance" not in terms:
        return quote
    return {
        **quote,
        "terms": {
            **terms,
            "provenance": {key: value for key, value in terms["provenance"].items() if key != "fixture"},
        },
    }


def reservation_dict(reservation):
    return {
        "id": reservation.id, "quoteId": reservation.quote_id, "inquiryId": reservation.inquiry_id,
        "chatId": reservation.inquiry.chat_id, "shipper": reservation.inquiry.chat.shipper,
        "containerId": reservation.container_id, "volume": float(reservation.volume),
        "createdAt": iso(reservation.held_at), "expiresAt": iso(reservation.expires_at), "status": reservation.status,
    }


def booking_dict(booking):
    return {
        "id": booking.id, "inquiryId": booking.inquiry_id, "shipper": booking.shipper,
        "containerId": booking.container_id, "volume": float(booking.volume),
        "priceMinor": booking.price_minor, "status": booking.status,
        "quoteId": booking.quote_id, "reservationId": booking.reservation_id,
    }


@transaction.atomic
def send_quote(run_id, inquiry_id, container_id, command_id):
    world, prior, key = _command(run_id, command_id, "quote.send", {"inquiryId": inquiry_id, "containerId": container_id})
    if prior is not None:
        return prior
    inquiry = _get(Inquiry, world, inquiry_id)
    container = _get(ContainerDeparture, world, container_id)
    if _pending(inquiry).exists():
        raise DomainError("pending_input", "Interpret this customer's pending input before sending commercial terms.")
    proposal = _current_proposal(world, inquiry, container)
    estimate = proposal.estimate
    valid_until = min(estimate.confirm_by_at, world.now + timedelta(minutes=30))
    terms = {
        "route": container.route, "origin": container.origin, "destination": container.destination,
        "scope": f"Collection, consolidation, and transport from {container.origin} to {container.destination} destination warehouse.",
        "pickupZone": inquiry.pickup_zone, "cargoReadyAt": iso(inquiry.cargo_ready_at),
        "latestDeliveryAt": iso(inquiry.latest_delivery_at), "volume": str(inquiry.volume),
        "cutoffAt": iso(container.cutoff_at), "departureAt": iso(container.departure_at), "arrivalAt": iso(container.arrival_at),
        "excluded": ["customs", "duties", "insurance", "last-mile delivery"], "subjectToAvailability": True,
    }
    inquiry.quotes.filter(status="sent").exclude(reservations__status__in=["active", "converted"]).update(status="superseded", updated_at=django_timezone.now())
    quote = Quote.objects.create(
        run_id=world.run_id, inquiry=inquiry, container=container, estimate=estimate,
        inquiry_revision=inquiry.revision, container_revision=container.revision,
        estimate_revision=estimate.revision, proposal_revision=proposal.revision, volume=inquiry.volume,
        price_minor=proposal.price_minor, terms=terms,
        cost_snapshot={"collectionMinor": estimate.collection_minor, "handlingMinor": estimate.handling_minor, "otherMinor": estimate.other_minor, "status": estimate.status},
        issued_at=world.now, valid_until=valid_until,
    )
    if inquiry.status not in ("reserved", "booked"):
        inquiry.status = "quoted"
        inquiry.save(update_fields=["status", "updated_at"])
    provisional = "Collection evidence is provisional; a reservation still requires confirmed evidence. " if estimate.status == "provisional" else ""
    _message(world, inquiry, f"Quote {quote.id}: ${quote.price_minor / 100:.2f} for {quote.volume} m³, {terms['scope']} Departure {terms['departureAt']}; estimated destination warehouse arrival {terms['arrivalAt']}. Price valid until {iso(valid_until)}. {provisional}Space is NOT reserved and remains subject to availability. Customs, duties, insurance, and last-mile delivery are excluded.", quote=quote)
    _activity(world, "Price quote sent — no space held", f"{quote.id}, ${quote.price_minor / 100:.2f}; no capacity change.", inquiry.id, container.id)
    _change(world, "quote.sent", inquiry.id, {"quoteId": quote.id, "containerId": container.id})
    return _save_receipt(key, quote_dict(quote))


@transaction.atomic
def reserve_space(run_id, inquiry_id, quote_id, command_id, renewal_message_id=None):
    world, prior, key = _command(run_id, command_id, "reservation.create", {"inquiryId": inquiry_id, "quoteId": quote_id, "renewalMessageId": renewal_message_id})
    if prior is not None:
        return prior
    inquiry = _get(Inquiry, world, inquiry_id)
    quote = _get(Quote, world, quote_id)
    if quote.inquiry_id != inquiry.id:
        raise DomainError("invalid_quote", "The quote belongs to another customer.")
    if inquiry.reservations.filter(status="active").exists() or inquiry.bookings.filter(status="confirmed").exists():
        raise DomainError("commitment_exists", "This enquiry already has a live hold or confirmed booking.")
    previous_hold = inquiry.reservations.filter(status__in=["expired", "released"]).order_by("-held_at").first()
    if previous_hold:
        if renewal_message_id is None:
            raise DomainError("fresh_interest_required", "An expired or declined hold cannot be renewed automatically; cite fresh customer interest.")
        renewal = _get(Message, world, renewal_message_id)
        boundary = previous_hold.expires_at if previous_hold.status == "expired" else previous_hold.status_changed_at
        if renewal.chat_id != inquiry.chat_id or renewal.sender != "shipper" or boundary is None or renewal.received_at < boundary or renewal.reservation_id == previous_hold.id:
            raise DomainError("fresh_interest_required", "Renewal requires a new customer request received after the prior hold ended.")
    if _pending(inquiry).exists():
        raise DomainError("pending_input", "Interpret this customer's pending input before reserving.")
    if world.review_required:
        raise DomainError("allocation_review", "New reservations are blocked until current allocation evidence is reviewed.")
    decisions = world.policy.get("decisions", [])
    applicable = [decision for decision in decisions if decision["inquiryId"] == inquiry.id and decision.get("containerId") in (None, quote.container_id)]
    if not applicable or any(decision["action"] != "allow" for decision in applicable):
        restriction = next((decision["action"] for decision in applicable if decision["action"] != "allow"), "wait")
        raise DomainError("allocation_restricted", INQUIRY_POLICY_REASONS[restriction])
    container = quote.container
    proposal = _current_proposal(world, inquiry, container)
    estimate = proposal.estimate
    if estimate.status != "confirmed":
        raise DomainError("unconfirmed_evidence", "Only confirmed collection evidence can support a reservation.")
    if quote.status != "sent" or world.now >= quote.valid_until:
        raise DomainError("quote_expired", "The price quote is no longer current or valid.")
    if quote.inquiry_revision != inquiry.revision or quote.container_revision != container.revision or quote.estimate_revision != estimate.revision or quote.proposal_revision != proposal.revision:
        raise DomainError("stale_quote", "Send a new quote matching the current requirements and evidence.")
    if quote.price_minor != proposal.price_minor or quote.volume != inquiry.volume:
        raise DomainError("stale_quote", "The quote no longer matches the proposed terms.")
    if quote.terms.get("route") != container.route or not _matching_lane(
        inquiry, quote.terms.get("origin"), quote.terms.get("destination")
    ) or (quote.terms.get("origin"), quote.terms.get("destination")) != (container.origin, container.destination):
        raise DomainError("stale_quote", "The quote no longer matches this departure's endpoints.")
    expires_at = min(world.now + timedelta(minutes=5), estimate.confirm_by_at, quote.valid_until, container.cutoff_at)
    if expires_at <= world.now:
        raise DomainError("confirmation_window_closed", "There is no usable customer confirmation window.")
    _, _, available = _capacity(container)
    if available < quote.volume:
        raise DomainError("insufficient_capacity", f"Only {available} m³ is available; {quote.volume} m³ is required.")
    reservation = Reservation.objects.create(run_id=world.run_id, inquiry=inquiry, quote=quote, container=container, volume=quote.volume, held_at=world.now, expires_at=expires_at)
    inquiry.status = "reserved"
    inquiry.save(update_fields=["status", "updated_at"])
    _message(world, inquiry, f"Reservation {reservation.id} now holds {reservation.volume} m³ against quote {quote.id} until {iso(expires_at)}. Reply 'Accept {reservation.id}' before that time to confirm the quoted terms and book.", quote=quote, reservation=reservation)
    _activity(world, "Space reserved", f"{reservation.id}: {reservation.volume} m³ held until {iso(expires_at)}; existing commitment is protected during later allocation reviews.", inquiry.id, container.id)
    _change(world, "reservation.created", inquiry.id, {"reservationId": reservation.id, "quoteId": quote.id, "containerId": container.id}, review=True)
    return _save_receipt(key, reservation_dict(reservation))


def _customer_evidence(world, inquiry, reservation, message_id, allow_quote_acceptance=False):
    message = _get(Message, world, message_id)
    if message.chat_id != inquiry.chat_id or message.sender != "shipper":
        raise DomainError("invalid_evidence", "Acceptance or decline must be supported by this customer's own message.")
    existing_hold_receipt = message.reservation_id == reservation.id and message.received_at >= reservation.held_at
    original_quote_intent = allow_quote_acceptance and message.quote_id == reservation.quote_id and message.interpretation in ("quote_acceptance", "acceptance") and message.received_at >= reservation.quote.issued_at
    if not existing_hold_receipt and not original_quote_intent:
        raise DomainError("invalid_evidence", "The customer message must support this reservation or its original accepted quote terms.")
    return message


def _require_receipt_order(inquiry, reservation, message):
    earlier = Message.objects.filter(chat=inquiry.chat, sender="shipper", sequence__lt=message.sequence).filter(
        Q(processed=False) | Q(interpretation="quote_acceptance", quote_id=reservation.quote_id)
    )
    if earlier.exists():
        raise DomainError("earlier_pending_input", "Resolve earlier customer receipts before acting on a later acceptance or decline.")


@transaction.atomic
def confirm_booking(run_id, inquiry_id, reservation_id, message_id, command_id):
    world, prior, key = _command(run_id, command_id, "booking.confirm", {"inquiryId": inquiry_id, "reservationId": reservation_id, "messageId": message_id})
    if prior is not None:
        return prior
    inquiry = _get(Inquiry, world, inquiry_id)
    reservation = _get(Reservation, world, reservation_id)
    if reservation.inquiry_id != inquiry.id:
        raise DomainError("invalid_reservation", "This reservation belongs to another customer.")
    message = _customer_evidence(world, inquiry, reservation, message_id, allow_quote_acceptance=True)
    booking = Booking.objects.filter(reservation=reservation).first()
    if booking:
        if booking.acceptance_message_id != message.id:
            raise DomainError("already_booked", "This hold has already been converted using a different acceptance.")
        return _save_receipt(key, booking_dict(booking))
    if reservation.status != "active":
        raise DomainError("inactive_reservation", "Only an active reservation can be converted to a booking.")
    if message.processed and message.interpretation != "quote_acceptance":
        raise DomainError("already_processed", "This message has already been interpreted; use its original acceptance evidence.")
    if message.received_at >= reservation.expires_at:
        raise DomainError("late_acceptance", "The customer acceptance was received at or after the reservation expiry.")
    _require_receipt_order(inquiry, reservation, message)
    # The real agent classifies acceptance; deterministic code verifies ownership, original terms,
    # receipt ordering, and single conversion. Current preferences/evidence cannot revoke a hold.
    quote = reservation.quote
    reservation.status = "converted"
    reservation.status_changed_at = world.now
    reservation.save(update_fields=["status", "status_changed_at", "updated_at"])
    booking = Booking.objects.create(
        run_id=world.run_id, inquiry=inquiry, quote=quote, reservation=reservation, acceptance_message=message,
        shipper=inquiry.chat.shipper, container=reservation.container, volume=reservation.volume,
        price_minor=quote.price_minor, confirmed_at=world.now,
        provenance={"source": "customer-acceptance", "messageId": message.id, "receivedAt": iso(message.received_at), "terms": quote.terms},
    )
    message.processed = True
    message.processed_at = world.now
    message.interpretation = "acceptance"
    message.save(update_fields=["processed", "processed_at", "interpretation", "updated_at"])
    inquiry.status = "booked"
    inquiry.save(update_fields=["status", "updated_at"])
    _message(world, inquiry, f"Confirmed: booking {booking.id} for {booking.volume} m³ at ${booking.price_minor / 100:.2f}, against quote {quote.id}. Departure {quote.terms['departureAt']}; estimated destination warehouse arrival {quote.terms['arrivalAt']}. Your shipment is booked.", quote=quote, reservation=reservation)
    _activity(world, "Booking confirmed", f"Customer receipt {message.id} at {iso(message.received_at)} converted {reservation.id}; capacity was not consumed twice.", inquiry.id, reservation.container_id, evidence={"messageId": message.id, "bookingId": booking.id})
    _change(world, "booking.confirmed", inquiry.id, {"bookingId": booking.id, "reservationId": reservation.id, "messageId": message.id}, review=True)
    return _save_receipt(key, booking_dict(booking))


@transaction.atomic
def release_reservation(run_id, inquiry_id, reservation_id, message_id, command_id):
    world, prior, key = _command(run_id, command_id, "reservation.release", {"inquiryId": inquiry_id, "reservationId": reservation_id, "messageId": message_id})
    if prior is not None:
        return prior
    inquiry = _get(Inquiry, world, inquiry_id)
    reservation = _get(Reservation, world, reservation_id)
    if reservation.inquiry_id != inquiry.id:
        raise DomainError("invalid_reservation", "This reservation belongs to another customer.")
    message = _customer_evidence(world, inquiry, reservation, message_id)
    if reservation.status == "released" and message.interpretation == "decline":
        return _save_receipt(key, reservation_dict(reservation))
    if reservation.status != "active" or message.processed:
        raise DomainError("inactive_reservation", "This hold or source message is no longer actionable.")
    _require_receipt_order(inquiry, reservation, message)
    reservation.status = "released"
    reservation.status_changed_at = world.now
    reservation.save(update_fields=["status", "status_changed_at", "updated_at"])
    message.processed = True
    message.processed_at = world.now
    message.interpretation = "decline"
    message.save(update_fields=["processed", "processed_at", "interpretation", "updated_at"])
    inquiry.status = "waitlisted" if inquiry.waitlist_opt_in else "quoted"
    inquiry.save(update_fields=["status", "updated_at"])
    _message(world, inquiry, f"Your decline was received. Reservation {reservation.id} has been released; no space remains held.", quote=reservation.quote, reservation=reservation)
    _activity(world, "Reservation declined by customer", f"Customer message {message.id} authorized release of {reservation.id}.", inquiry.id, reservation.container_id, evidence={"messageId": message.id})
    _change(world, "reservation.released", inquiry.id, {"reservationId": reservation.id, "messageId": message.id, "containerId": reservation.container_id}, review=True)
    return _save_receipt(key, reservation_dict(reservation))


@transaction.atomic
def send_reply(run_id, inquiry_id, text, command_id):
    world, prior, key = _command(run_id, command_id, "reply.send", {"inquiryId": inquiry_id, "text": text})
    if prior is not None:
        return prior
    inquiry = _get(Inquiry, world, inquiry_id)
    if not isinstance(text, str) or not text.strip() or len(text) > 20000:
        raise DomainError("invalid_input", "Reply must contain 1–20000 characters.", 400)
    message = _message(world, inquiry, text.strip())
    _activity(world, "Agent reply sent", text.strip(), inquiry.id)
    _change(world, "message.sent", inquiry.id, {"messageId": message.id})
    return _save_receipt(key, {"messageId": message.id, "inquiryId": inquiry.id, "at": iso(message.received_at)})


def _outstanding_assessments(world):
    """Current comparisons are required, not confirmed or complete provider evidence."""
    inquiries = list(
        Inquiry.objects.filter(
            run_id=world.run_id, status__in=["open", "quoted", "waitlisted"],
            volume__isnull=False, cargo_ready_at__isnull=False, latest_delivery_at__isnull=False,
        ).exclude(origin="").exclude(destination="").exclude(pickup_zone="")
        .exclude(reservations__status="active").exclude(bookings__status="confirmed")
        .order_by("id")
    )
    containers = list(ContainerDeparture.objects.filter(run_id=world.run_id, status="open", cutoff_at__gt=world.now).order_by("id"))
    estimates = {(value.inquiry_id, value.container_id): value for value in FulfilmentEstimate.objects.filter(run_id=world.run_id)}
    proposals = {(value.inquiry_id, value.container_id): value for value in Proposal.objects.filter(run_id=world.run_id)}
    outstanding = []
    for inquiry in inquiries:
        for container in containers:
            if not _matching_lane(inquiry, container.origin, container.destination):
                continue
            pair = (inquiry.id, container.id)
            estimate = estimates.get(pair)
            proposal = proposals.get(pair)
            reason = None
            if proposal is None:
                reason = "missing_proposal"
            elif proposal.inquiry_revision != inquiry.revision:
                reason = "stale_requirements"
            elif proposal.container_revision != container.revision:
                reason = "stale_container"
            elif proposal.estimate_id != (estimate.id if estimate else None) or proposal.estimate_revision != (estimate.revision if estimate else None):
                reason = "stale_estimate"
            if reason:
                outstanding.append({
                    "assessmentId": f"{inquiry.id}:{container.id}",
                    "inquiryId": inquiry.id, "containerId": container.id, "reason": reason,
                    "proposalId": proposal.id if proposal else None,
                    "inquiryRevision": inquiry.revision, "containerRevision": container.revision,
                    "estimateId": estimate.id if estimate else None, "estimateRevision": estimate.revision if estimate else None,
                })
    return outstanding


@transaction.atomic
def publish_policy(run_id, expected_revision, decisions, summary):
    world = _lock_world(run_id)
    if expected_revision != world.allocation_revision:
        raise DomainError("stale_policy", "Allocation evidence changed since this policy was reviewed.")
    if Message.objects.filter(run_id=world.run_id, sender="shipper", processed=False).exists():
        raise DomainError("pending_input", "A policy cannot skip unclassified customer input.")
    normalized = []
    keys = set()
    if not isinstance(decisions, list):
        raise DomainError("invalid_input", "Policy decisions must be a list.", 400)
    for decision in decisions:
        if not isinstance(decision, dict) or set(decision) - {"inquiryId", "containerId", "action", "reason", "revisitAt"}:
            raise DomainError("invalid_input", "Invalid allocation decision.", 400)
        inquiry = _get(Inquiry, world, decision.get("inquiryId"))
        container_id = decision.get("containerId")
        if container_id is not None:
            _get(ContainerDeparture, world, container_id)
        action = decision.get("action")
        if action not in ("allow", "wait", "needs_evidence") or not isinstance(decision.get("reason"), str) or not decision["reason"].strip():
            raise DomainError("invalid_input", "Every policy decision needs an action and explanation.", 400)
        pair = (inquiry.id, container_id)
        if pair in keys:
            raise DomainError("invalid_input", "Policy contains duplicate enquiry/departure decisions.", 400)
        keys.add(pair)
        entry = {"inquiryId": inquiry.id, "containerId": container_id, "action": action, "reason": decision["reason"].strip()}
        if decision.get("revisitAt") is not None:
            revisit = _date(decision["revisitAt"], "revisitAt")
            if revisit <= world.now:
                raise DomainError("invalid_input", "A timed reconsideration must be in the simulation future.", 400)
            entry["revisitAt"] = iso(revisit)
        normalized.append(entry)
    active_ids = set(Inquiry.objects.filter(run_id=world.run_id).exclude(status__in=["closed", "booked"]).values_list("id", flat=True))
    covered_ids = {entry["inquiryId"] for entry in normalized}
    if active_ids - covered_ids:
        raise DomainError("incomplete_policy", "Review must explicitly address every active enquiry; omitted enquiries cannot race the selected one.")
    eligible_inquiries = {
        inquiry.id: inquiry
        for inquiry in Inquiry.objects.filter(run_id=world.run_id, status__in=["open", "quoted", "waitlisted"])
        .exclude(reservations__status="active").exclude(bookings__status="confirmed")
    }
    authorizes_new_hold = any(entry["action"] == "allow" and entry["inquiryId"] in eligible_inquiries for entry in normalized)
    if authorizes_new_hold:
        outstanding = _outstanding_assessments(world)
        if outstanding:
            ids = ", ".join(entry["assessmentId"] for entry in outstanding)
            raise DomainError("pending_proposals", f"Complete first/current comparisons before authorizing new reservations. Outstanding assessments: {ids}.")
        totals = {}
        allowed_inquiries = set()
        for entry in normalized:
            if entry["action"] != "allow" or entry["inquiryId"] not in eligible_inquiries:
                continue
            inquiry = eligible_inquiries[entry["inquiryId"]]
            if entry["containerId"] is None:
                raise DomainError("allocation_capacity_conflict", f"New permission for enquiry {inquiry.id} must identify a concrete container; choose one feasible departure, not a global allow.")
            if inquiry.id in allowed_inquiries:
                raise DomainError("allocation_capacity_conflict", f"Enquiry {inquiry.id} has multiple alternative allow permissions. Choose one concrete departure per indivisible shipment.")
            if inquiry.volume is None:
                raise DomainError("allocation_capacity_conflict", f"Enquiry {inquiry.id} has unknown volume; request evidence instead of authorizing uncountable new capacity.")
            allowed_inquiries.add(inquiry.id)
            container_id = entry["containerId"]
            container = _get(ContainerDeparture, world, container_id)
            if not _matching_lane(inquiry, container.origin, container.destination):
                raise DomainError("allocation_capacity_conflict", "New permission must identify a departure matching the customer's origin and destination.")
            totals[container_id] = totals.get(container_id, Decimal(0)) + inquiry.volume
        for container_id, total in sorted(totals.items()):
            container = _get(ContainerDeparture, world, container_id)
            _, _, available = _capacity(container)
            if total > available:
                raise DomainError("allocation_capacity_conflict", f"{container_id}: allowed new volume totals {total} m³ but available capacity is {available} m³ after existing bookings and holds. Publish a capacity-feasible subset with explicit waits for competitors.")
    normalized.sort(key=lambda entry: (entry["inquiryId"], entry.get("containerId") or ""))
    policy = {"decisions": normalized, "reviewedAllocationRevision": expected_revision, "summary": str(summary).strip()}
    unchanged = world.policy.get("decisions") == normalized and world.policy.get("reviewedAllocationRevision") == expected_revision and not world.review_required
    if unchanged:
        return {"allocationRevision": world.allocation_revision, "reviewRequired": False, "decisions": normalized, "changed": False}
    world.policy = policy
    world.review_required = False
    _activity(world, "Allocation review published", str(summary).strip(), kind="decision", evidence={"allocationRevision": expected_revision, "decisions": normalized})
    _change(world, "policy.published", payload={"allocationRevision": expected_revision, "decisions": normalized})
    return {"allocationRevision": world.allocation_revision, "reviewRequired": False, "decisions": normalized, "changed": True}


@transaction.atomic
def record_progress(run_id, inquiry_id, title, detail, kind="decision"):
    world = _lock_world(run_id)
    if inquiry_id is not None:
        _get(Inquiry, world, inquiry_id)
    if kind not in ("evidence", "decision", "action") or not title or len(title) > 240:
        raise DomainError("invalid_input", "Invalid progress activity.", 400)
    activity = _activity(world, title, detail, inquiry_id, kind=kind)
    _change(world, "progress.recorded", inquiry_id, {"activityId": activity.id})
    return {"activityId": activity.id, "at": iso(activity.at)}


@transaction.atomic
def cancel_booking(run_id, booking_id, command_id):
    world, prior, key = _command(run_id, command_id, "booking.cancel", {"bookingId": booking_id})
    if prior is not None:
        return prior
    booking = _get(Booking, world, booking_id)
    if booking.status == "cancelled":
        return _save_receipt(key, _action(world, "Booking already cancelled.", booking.id))
    if world.now >= booking.container.departure_at:
        raise DomainError("already_departed", "The demo permits cancellation only before departure.")
    booking.status = "cancelled"
    booking.cancelled_at = world.now
    booking.save(update_fields=["status", "cancelled_at", "updated_at"])
    if booking.inquiry:
        inquiry = booking.inquiry
        inquiry.status = "closed"
        inquiry.closed_reason = "booking_cancelled"
        inquiry.save(update_fields=["status", "closed_reason", "updated_at"])
        _message(world, inquiry, f"Confirmed cancellation of booking {booking.id}. The booked space has been released.", source="system", quote=booking.quote, reservation=booking.reservation)
    _activity(world, "Booking cancellation confirmed", f"{booking.id} released {booking.volume} m³ from {booking.container_id}.", booking.inquiry_id, booking.container_id, source="operator")
    event = _change(world, "booking.cancelled", booking.inquiry_id, {"bookingId": booking.id, "containerId": booking.container_id, "volume": str(booking.volume)}, review=True)
    booking.cancellation_event_id = event.id
    booking.save(update_fields=["cancellation_event_id", "updated_at"])
    return _save_receipt(key, _action(world, "Booking cancelled; capacity released.", booking.id))


@transaction.atomic
def update_estimate(run_id, estimate_id, command_id, changes):
    world, prior, key = _command(run_id, command_id, "estimate.update", {"estimateId": estimate_id, "changes": changes})
    if prior is not None:
        return prior
    estimate = _get(FulfilmentEstimate, world, estimate_id)
    fields = {"status": "status", "warehouseArrivalAt": "warehouse_arrival_at", "confirmByAt": "confirm_by_at", "collectionMinor": "collection_minor", "handlingMinor": "handling_minor", "otherMinor": "other_minor"}
    if not changes or set(changes) - fields.keys():
        raise DomainError("invalid_input", "Supply supported estimate changes.", 400)
    values = {}
    for name, value in changes.items():
        if name == "status":
            if value not in ("provisional", "confirmed", "unavailable"):
                raise DomainError("invalid_input", "Invalid provider status.", 400)
        elif name.endswith("At"):
            value = _date(value, name)
        else:
            value = _money(value, name)
        values[fields[name]] = value
    if all(getattr(estimate, field) == value for field, value in values.items()):
        return _save_receipt(key, _action(world, "Estimate unchanged.", estimate.id))
    estimate.history = estimate.history + [estimate_dict(estimate) | {"history": []}]
    for field, value in values.items():
        setattr(estimate, field, value)
    estimate.revision += 1
    estimate.observed_at = world.now
    estimate.save()
    overrides = dict(world.provider_config.get("estimateOverrides", {}))
    override_key = f"{estimate.inquiry_id}:{estimate.container_id}"
    overrides[override_key] = {**overrides.get(override_key, {}), **{field: iso(value) if isinstance(value, datetime) else value for field, value in values.items()}}
    world.provider_config = {**world.provider_config, "estimateOverrides": overrides}
    world.save(update_fields=["provider_config", "updated_at"])
    event = _change(world, "fulfilment.updated", estimate.inquiry_id, {"estimateId": estimate.id, "containerId": estimate.container_id, "estimateRevision": estimate.revision, "source": "operator"}, review=True)
    estimate.source_event_ids = [event.id]
    estimate.save(update_fields=["source_event_ids", "updated_at"])
    _activity(world, "Collection evidence amended", f"{estimate.id} revision {estimate.revision}: " + ", ".join(changes), estimate.inquiry_id, estimate.container_id, kind="evidence", source="operator", evidence={"estimateId": estimate.id, "revision": estimate.revision, "eventId": event.id})
    if Reservation.objects.filter(inquiry=estimate.inquiry, container=estimate.container, status="active").exists() or Booking.objects.filter(inquiry=estimate.inquiry, container=estimate.container, status="confirmed").exists():
        _activity(world, "Existing commitment requires attention", "Provider evidence changed after a capacity commitment. The hold/booking remains protected; no silent repricing, cancellation, or reassignment occurred.", estimate.inquiry_id, estimate.container_id, kind="evidence", source="system")
    return _save_receipt(key, _action(world, "Estimate updated; allocation review required.", estimate.id))


@transaction.atomic
def update_container(run_id, container_id, command_id, changes):
    world, prior, key = _command(run_id, command_id, "container.update", {"containerId": container_id, "changes": changes})
    if prior is not None:
        return prior
    container = _get(ContainerDeparture, world, container_id)
    fields = {"cutoffAt": "cutoff_at", "departureAt": "departure_at", "arrivalAt": "arrival_at"}
    if not changes or set(changes) - fields.keys():
        raise DomainError("invalid_input", "Supply supported schedule changes.", 400)
    values = {fields[name]: _date(value, name) for name, value in changes.items()}
    if any(value is None for value in values.values()):
        raise DomainError("invalid_input", "Container schedule timestamps cannot be null.", 400)
    cutoff = values.get("cutoff_at", container.cutoff_at)
    departure = values.get("departure_at", container.departure_at)
    arrival = values.get("arrival_at", container.arrival_at)
    if not cutoff <= departure < arrival:
        raise DomainError("invalid_schedule", "Cutoff must precede departure, and departure must precede arrival.", 400)
    if all(getattr(container, field) == value for field, value in values.items()):
        return _save_receipt(key, _action(world, "Container schedule unchanged.", container.id))
    for field, value in values.items():
        setattr(container, field, value)
    container.revision += 1
    container.status = "departed" if world.now >= departure else "closed" if world.now >= cutoff else "open"
    container.save()
    _activity(world, "Container schedule amended", f"{container.id} schedule revision {container.revision}; prior quotes preserve their original terms.", container_id=container.id, kind="evidence", source="operator", evidence={"containerId": container.id, "revision": container.revision})
    _change(world, "container.schedule_updated", payload={"containerId": container.id, "containerRevision": container.revision, "changes": {name: iso(value) for name, value in values.items()}}, review=True)
    if container.reservations.filter(status="active").exists() or container.bookings.filter(status="confirmed").exists():
        _activity(world, "Committed schedule changed", "Existing holds and bookings retain immutable quoted terms. Review the operational exception; no commitment was revoked.", container_id=container.id, kind="evidence", source="system")
    return _save_receipt(key, _action(world, "Container schedule updated.", container.id))


@transaction.atomic
def advance_clock(run_id, command_id, minutes):
    world, prior, key = _command(run_id, command_id, "clock.advance", {"minutes": minutes})
    if prior is not None:
        return prior
    if isinstance(minutes, bool) or not isinstance(minutes, int) or minutes <= 0:
        raise DomainError("invalid_input", "Advance by a positive integer number of minutes.", 400)
    try:
        world.now += timedelta(minutes=minutes)
    except (OverflowError, ValueError):
        raise DomainError("invalid_input", "Clock advancement is outside supported timestamps.", 400)
    for container in ContainerDeparture.objects.filter(run_id=world.run_id):
        status = "departed" if world.now >= container.departure_at else "closed" if world.now >= container.cutoff_at else "open"
        if container.status != status:
            container.status = status
            container.revision += 1
            container.save(update_fields=["status", "revision", "updated_at"])
    _activity(world, "Simulation clock advanced", f"Advanced by {minutes} minutes to {iso(world.now)}. Model/runtime latency does not advance business time.", source="operator", kind="evidence")
    _change(world, "clock.advanced", payload={"minutes": minutes}, review=True)
    expired = _expire_holds(world)
    protected = list(Reservation.objects.filter(run_id=world.run_id, status="active", expires_at__lte=world.now).values_list("id", flat=True))
    if protected:
        _activity(world, "Timely raw customer input protects overdue hold", "Awaiting interpretation of pre-expiry receipt(s); capacity cannot be reallocated early: " + ", ".join(protected), kind="evidence", source="system")
    return _save_receipt(key, _action(world, f"Clock advanced; {len(expired)} hold(s) expired, {len(protected)} awaiting timely input interpretation."))


@transaction.atomic
def reset_world(run_id, command_id, scenario_id):
    world, prior, key = _command(run_id, command_id, "world.reset", {"scenarioId": scenario_id})
    if prior is not None:
        return prior
    from .seed import reset_ledger
    reset_ledger(world, scenario_id)
    return _save_receipt(key, _action(world, f"Reset to {scenario_id}; old-run work is isolated."))


def snapshot():
    from .snapshots import world_snapshot
    return world_snapshot()


def _inquiry_policy(world, inquiry):
    """Expose operational permissions, never the allocator's comparative rationale."""
    internal = [entry for entry in world.policy.get("decisions", []) if entry["inquiryId"] == inquiry.id]
    decisions = []
    for entry in internal:
        applicable = [value for value in internal if value.get("containerId") in (None, entry.get("containerId"))]
        decision = {
            "inquiryId": inquiry.id, "containerId": entry.get("containerId"), "action": entry["action"],
            "eligible": not world.review_required and inquiry.status in ("open", "quoted", "waitlisted")
            and entry["action"] == "allow" and all(value["action"] == "allow" for value in applicable),
            "reason": INQUIRY_POLICY_REASONS[entry["action"]],
        }
        if entry.get("revisitAt") is not None:
            decision["revisitAt"] = entry["revisitAt"]
        decisions.append(decision)
    return {
        "decisions": decisions, "reviewRequired": world.review_required,
        "reviewedAllocationRevision": world.policy.get("reviewedAllocationRevision"),
    }


@transaction.atomic
def get_agent_context(run_id, inquiry_id=None):
    world = _lock_world(run_id)
    state = snapshot()
    inquiry_states = {value["id"]: value for value in state["inquiries"]}
    requirements = {}
    for inquiry in Inquiry.objects.filter(run_id=world.run_id).select_related("chat"):
        requirements[inquiry.id] = {
            "inquiryId": inquiry.id, "chatId": inquiry.chat_id, "shipper": inquiry.chat.shipper,
            "revision": inquiry.revision, "volume": float(inquiry.volume) if inquiry.volume is not None else None,
            "origin": inquiry.origin or None, "destination": inquiry.destination or None, "pickupZone": inquiry.pickup_zone,
            "cargoReadyAt": iso(inquiry.cargo_ready_at), "latestDeliveryAt": iso(inquiry.latest_delivery_at),
            "responseDueAt": iso(inquiry.response_due_at), "budgetMinor": inquiry.budget_minor,
            "waitlistOptIn": inquiry.waitlist_opt_in, "status": inquiry.status, "summary": inquiry.summary,
            "agentState": inquiry_states[inquiry.id]["agentState"],
            "waitingReason": inquiry_states[inquiry.id].get("waitingReason"),
        }
    pending = list(Message.objects.filter(run_id=world.run_id, sender="shipper", processed=False).select_related("chat__inquiry"))
    common = {
        "runId": str(world.run_id), "now": iso(world.now),
        "allocationRevision": world.allocation_revision, "reviewRequired": world.review_required,
        "commercialPolicy": {"referenceRateMinorPerM3": REFERENCE_RATE, "minimumContributionMinor": MIN_CONTRIBUTION, "holdMinutes": 5},
        "demandProfiles": world.provider_config.get("demandProfiles", {}),
    }
    common["availableRoutes"] = [
        {"route": route, "origin": origin, "destination": destination}
        for route, origin, destination in sorted({
            (value["route"], value["origin"], value["destination"])
            for value in state["containers"] if value["origin"] and value["destination"]
        })
    ]
    proposals = [proposal_dict(value) for value in Proposal.objects.filter(run_id=world.run_id)]
    quotes = [_agent_quote(value) for value in state["quotes"]]
    if inquiry_id is None:
        # Orchestrator gets comparative commercial facts, not customers' private transcripts.
        outstanding = _outstanding_assessments(world)
        return {
            **common, "containers": state["containers"], "inquiries": list(requirements.values()),
            "proposals": proposals, "quotes": quotes, "reservations": state["reservations"],
            "bookings": state["bookings"], "estimates": [estimate_dict(value) for value in FulfilmentEstimate.objects.filter(run_id=world.run_id)],
            "policy": world.policy, "pendingMessageIds": [value.id for value in pending],
            "pendingInputs": [{"messageId": value.id, "inquiryId": value.chat.inquiry.id, "receivedAt": iso(value.received_at)} for value in pending],
            "activities": [value for value in state["activities"] if value["source"] != "seed"],
            "outstandingAssessments": outstanding,
        }
    inquiry = _get(Inquiry, world, inquiry_id)
    chat = next(value for value in state["chats"] if value["id"] == inquiry.chat_id)
    messages = []
    for value in inquiry.chat.messages.all():
        messages.append({
            "id": value.id, "sender": value.sender, "text": value.text,
            "receivedAt": iso(value.received_at), "sequence": value.sequence, "processed": value.processed,
            "interpretation": value.interpretation, "quoteId": value.quote_id, "reservationId": value.reservation_id,
        })
    candidates = [
        value for value in state["containers"]
        if _matching_lane(inquiry, value["origin"], value["destination"])
    ]
    candidate_ids = {value["id"] for value in candidates}
    candidate_routes = {value["route"] for value in candidates}
    return {
        **common, "inquiry": requirements[inquiry.id], "requirements": requirements[inquiry.id],
        "demandProfiles": {route: profile for route, profile in common["demandProfiles"].items() if route in candidate_routes},
        "chat": chat, "messages": messages, "pendingMessageIds": [value.id for value in pending if value.chat_id == inquiry.chat_id],
        "candidates": candidates, "containers": candidates,
        "estimates": [estimate_dict(value) for value in inquiry.estimates.filter(container_id__in=candidate_ids)],
        "proposals": [value for value in proposals if value["inquiryId"] == inquiry.id and value["containerId"] in candidate_ids],
        "quotes": [value for value in quotes if value["inquiryId"] == inquiry.id],
        "reservations": [value for value in state["reservations"] if value["inquiryId"] == inquiry.id],
        "bookings": [value for value in state["bookings"] if value["inquiryId"] == inquiry.id],
        "policy": _inquiry_policy(world, inquiry),
    }

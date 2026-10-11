"""Repeatable fixtures contain historical evidence/commitments, never future agent choices."""

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from django.db import transaction

from core.errors import DomainError
from .models import Activity, Booking, Chat, ContainerDeparture, Event, FulfilmentEstimate, Inquiry, Message, Proposal, Quote, Reservation, World
from .services import SCENARIOS, _activity, _change, iso

START = datetime(2026, 10, 12, 9, tzinfo=timezone.utc)


def _historical_booking(world, container, number, volume):
    volume = Decimal(str(volume))
    suffix = f"{number:02d}"
    shipper = f"Existing shipper {number}"
    chat = Chat.objects.create(id=f"CHAT-SEED-{suffix}", run_id=world.run_id, shipper=shipper)
    inquiry = Inquiry.objects.create(
        id=f"I-SEED-{suffix}", run_id=world.run_id, chat=chat, volume=volume,
        origin=container.origin, destination=container.destination, pickup_zone="Z1",
        cargo_ready_at=START - timedelta(hours=1), latest_delivery_at=datetime(2026, 10, 20, 18, tzinfo=timezone.utc),
        status="booked", summary=f"Historical confirmed shipment of {volume} m³; seeded ledger evidence, not a new agent decision.",
    )
    source = Event.objects.create(run_id=world.run_id, kind="seed.commitment", inquiry_id=inquiry.id, payload={"source": "seed", "fixture": world.scenario_id, "bookingId": f"BK-{suffix}", "occurredAt": iso(START - timedelta(minutes=8))})
    estimate = FulfilmentEstimate.objects.create(
        id=f"E-SEED-{suffix}", run_id=world.run_id, inquiry=inquiry, container=container,
        inquiry_revision=1, container_revision=1, status="confirmed",
        warehouse_arrival_at=START.replace(hour=14), confirm_by_at=START.replace(hour=11, minute=30),
        collection_minor=25000, handling_minor=int(volume * 2500), other_minor=0,
        observed_at=START - timedelta(minutes=15), source_event_ids=[source.id],
    )
    terms = {
        "route": container.route, "origin": container.origin, "destination": container.destination,
        "scope": f"Collection, consolidation, and transport from {container.origin} to {container.destination} destination warehouse.",
        "pickupZone": "Z1", "cargoReadyAt": iso(inquiry.cargo_ready_at), "latestDeliveryAt": iso(inquiry.latest_delivery_at),
        "volume": str(volume), "cutoffAt": iso(container.cutoff_at), "departureAt": iso(container.departure_at), "arrivalAt": iso(container.arrival_at),
        "excluded": ["customs", "duties", "insurance", "last-mile delivery"], "subjectToAvailability": True,
        "provenance": {"source": "seed", "fixture": world.scenario_id, "sourceEventId": source.id},
    }
    quote = Quote.objects.create(
        id=f"Q-SEED-{suffix}", run_id=world.run_id, inquiry=inquiry, container=container, estimate=estimate,
        inquiry_revision=1, container_revision=1, estimate_revision=1, proposal_revision=1,
        volume=volume, price_minor=int(volume * 12500), terms=terms,
        cost_snapshot={"collectionMinor": estimate.collection_minor, "handlingMinor": estimate.handling_minor, "otherMinor": 0, "status": "confirmed"},
        issued_at=START - timedelta(minutes=11), valid_until=START.replace(hour=11, minute=30),
    )
    reservation = Reservation.objects.create(
        id=f"R-SEED-{suffix}", run_id=world.run_id, inquiry=inquiry, quote=quote, container=container,
        volume=volume, held_at=START - timedelta(minutes=10), expires_at=START - timedelta(minutes=5),
        status="converted", status_changed_at=START - timedelta(minutes=8),
    )
    acceptance = Message.objects.create(
        id=f"M-SEED-{suffix}", run_id=world.run_id, chat=chat, sender="shipper",
        text=f"Historical customer acceptance: accept reservation {reservation.id}, quote {quote.id}, for {volume} m³ at ${quote.price_minor / 100:.2f}. This is seeded evidence of an existing commitment.",
        received_at=START - timedelta(minutes=8), sequence=1, processed=True,
        processed_at=START - timedelta(minutes=8), interpretation="acceptance", source="seed", quote=quote, reservation=reservation,
    )
    booking = Booking.objects.create(
        id=f"BK-{suffix}", run_id=world.run_id, inquiry=inquiry, quote=quote, reservation=reservation,
        acceptance_message=acceptance, shipper=shipper, container=container, volume=volume,
        price_minor=quote.price_minor, confirmed_at=START - timedelta(minutes=8),
        provenance={"source": "seed", "fixture": world.scenario_id, "sourceEventId": source.id, "messageId": acceptance.id, "terms": terms},
    )
    Activity.objects.create(
        run_id=world.run_id, inquiry_id=inquiry.id, container_id=container.id, at=booking.confirmed_at,
        kind="evidence", title="Historical booking loaded", source="seed",
        detail=f"{booking.id}: {volume} m³ already confirmed. Quote {quote.id}, converted hold {reservation.id}, customer acceptance {acceptance.id}, source event {source.id}. Not an agent reply or future allocation.",
        evidence=booking.provenance,
    )


def reset_ledger(world, scenario_id):
    """Caller holds World inside an atomic transaction; receipts/outbox history survive reset."""
    if scenario_id not in SCENARIOS:
        raise DomainError("invalid_scenario", "Choose competition, recovery, booked, or collection-delay.", 400)
    for model in (Booking, Message, Reservation, Quote, Proposal, FulfilmentEstimate, Inquiry, Chat, ContainerDeparture, Activity):
        model.objects.all().delete()
    world.run_id = uuid.uuid4()
    world.now = START
    world.scenario_id = scenario_id
    world.review_required = False
    world.allocation_revision += 1
    world.policy = {"decisions": [], "summary": "Historical ledger only; no active enquiry is allocated."}
    world.provider_config = {
        "firstEnquiryProvisional": scenario_id in ("competition", "collection-delay"),
        "pickupZones": {"Z1": 25000, "Z2": 15000},
        "demandProfiles": {
            route: {
                "eligibleEnquiriesPerHour": 2, "typicalVolume": 4,
                "typicalContributionRangeMinor": [15000, 35000], "historicalConversionRate": 0.65,
                "asOf": iso(START - timedelta(days=1)),
                "source": "seeded generic historical demand estimate for this lane; not scripted future arrivals",
            }
            for route in ("R1", "R2", "R3")
        },
    }
    world.save()
    c1 = ContainerDeparture.objects.create(
        id="C1", run_id=world.run_id, capacity=Decimal("30"), route="R1",
        origin="Singapore", destination="Rotterdam",
        cutoff_at=START.replace(hour=16), departure_at=datetime(2026, 10, 13, 6, tzinfo=timezone.utc),
        arrival_at=datetime(2026, 10, 18, 12, tzinfo=timezone.utc), committed_transport_minor=150000,
    )
    if scenario_id == "collection-delay":
        ContainerDeparture.objects.create(
            id="C2", run_id=world.run_id, capacity=Decimal("30"), route="R1",
            origin="Singapore", destination="Rotterdam",
            cutoff_at=datetime(2026, 10, 13, 16, tzinfo=timezone.utc), departure_at=datetime(2026, 10, 14, 6, tzinfo=timezone.utc),
            arrival_at=datetime(2026, 10, 19, 12, tzinfo=timezone.utc), committed_transport_minor=150000,
        )
    for container_id, route, origin, destination in (
        ("C3", "R2", "Mumbai", "Dubai"),
        ("C4", "R3", "Shanghai", "Hamburg"),
    ):
        ContainerDeparture.objects.create(
            id=container_id, run_id=world.run_id, capacity=Decimal("30"), route=route,
            origin=origin, destination=destination,
            cutoff_at=c1.cutoff_at, departure_at=c1.departure_at, arrival_at=c1.arrival_at,
            committed_transport_minor=150000,
        )
    for number, volume in enumerate({"competition": [24], "recovery": [25, 3], "booked": [25, 4], "collection-delay": [25]}[scenario_id], start=1):
        _historical_booking(world, c1, number, volume)
    _activity(world, "Demo ledger reset", f"{scenario_id} fixture loaded at {iso(START)}. Start an independent empty chat and submit real customer input; no synthetic agent replies or future decisions were seeded.", source="seed", kind="evidence")
    _change(world, "world.reset", payload={"scenarioId": scenario_id, "runId": str(world.run_id)})
    return world


@transaction.atomic
def seed_demo(scenario_id="competition", if_empty=False):
    world, created = World.objects.get_or_create(pk=1, defaults={"now": START, "scenario_id": scenario_id})
    world = World.objects.select_for_update().get(pk=1)
    if if_empty and not created:
        return world, False
    return reset_ledger(world, scenario_id), True

from django.db import transaction

from .models import Activity, Booking, Chat, ContainerDeparture, FulfilmentEstimate, Inquiry, Message, Quote, Reservation, World
from .observer import observer_snapshot
from .services import _capacity, booking_dict, estimate_dict, get_world, iso, quote_dict, reservation_dict


@transaction.atomic
def world_snapshot():
    # Keep a coherent, short read snapshot with the same lock all fact writers use.
    world = World.objects.select_for_update().filter(pk=1).first()
    if world is None:
        get_world()  # Raises the shared typed unavailable error.
    from orchestration.models import AgentSession
    from orchestration.runtime import runtime_status

    run = world.run_id
    inquiries = list(Inquiry.objects.filter(run_id=run).select_related("chat").order_by("created_at", "id"))
    inquiry_by_chat = {value.chat_id: value for value in inquiries}
    sessions = {value.inquiry_id: value for value in AgentSession.objects.filter(run_id=run, kind="inquiry")}
    bookings = list(Booking.objects.filter(run_id=run).order_by("confirmed_at", "id"))
    booking_by_hold = {value.reservation_id: value.id for value in bookings if value.reservation_id}
    messages = list(Message.objects.filter(run_id=run).order_by("chat_id", "sequence"))
    messages_by_chat = {}
    for message in messages:
        value = {"id": message.id, "sender": message.sender, "text": message.text, "at": iso(message.received_at), "source": message.source}
        if message.quote_id:
            value["quoteId"] = message.quote_id
        if message.reservation_id:
            value["reservationId"] = message.reservation_id
            if message.reservation_id in booking_by_hold:
                value["bookingId"] = booking_by_hold[message.reservation_id]
        messages_by_chat.setdefault(message.chat_id, []).append(value)
    chats = [
        {"id": chat.id, "shipper": chat.shipper, "inquiryId": inquiry_by_chat[chat.id].id if chat.id in inquiry_by_chat else None, "messages": messages_by_chat.get(chat.id, [])}
        for chat in Chat.objects.filter(run_id=run).order_by("created_at", "id")
    ]
    reservations = list(Reservation.objects.filter(run_id=run).select_related("inquiry__chat").order_by("held_at", "id"))
    quotes = list(Quote.objects.filter(run_id=run).select_related("inquiry__chat").order_by("issued_at", "id"))
    inquiry_values = []
    for inquiry in inquiries:
        container_id = next((value.container_id for value in bookings if value.inquiry_id == inquiry.id and value.status == "confirmed"), None)
        if container_id is None:
            container_id = next((value.container_id for value in reservations if value.inquiry_id == inquiry.id and value.status == "active"), None)
        if container_id is None:
            container_id = next((value.container_id for value in reversed(quotes) if value.inquiry_id == inquiry.id and value.status == "sent"), None)
        session = sessions.get(inquiry.id)
        agent_state = session.status if session and session.status in ("idle", "working", "waiting", "error") else "idle"
        value = {
            "id": inquiry.id, "chatId": inquiry.chat_id, "shipper": inquiry.chat.shipper,
            "volume": float(inquiry.volume) if inquiry.volume is not None else None,
            "origin": inquiry.origin or None, "destination": inquiry.destination or None,
            "status": inquiry.status, "containerId": container_id, "summary": inquiry.summary, "agentState": agent_state,
        }
        if inquiry.response_due_at:
            value["responseDueAt"] = iso(inquiry.response_due_at)
        if session and session.waiting_reason:
            value["waitingReason"] = session.waiting_reason
        inquiry_values.append(value)
    containers = []
    for container in ContainerDeparture.objects.filter(run_id=run).order_by("id"):
        booked, reserved, available = _capacity(container)
        containers.append({
            "id": container.id, "route": container.route, "origin": container.origin,
            "destination": container.destination, "capacity": float(container.capacity),
            "booked": float(booked), "reserved": float(reserved), "available": float(available),
            "cutoffAt": iso(container.cutoff_at), "departureAt": iso(container.departure_at),
            "arrivalAt": iso(container.arrival_at), "status": container.status,
        })
    activities = [
        {"id": value.id, "inquiryId": value.inquiry_id, "containerId": value.container_id, "at": iso(value.at), "kind": value.kind, "title": value.title, "detail": value.detail, "source": value.source}
        for value in Activity.objects.filter(run_id=run).order_by("created_at", "id")
    ]
    return {
        "runId": str(run), "revision": world.revision, "allocationRevision": world.allocation_revision,
        "scenarioId": world.scenario_id, "now": iso(world.now),
        "agentStatus": runtime_status(), "chats": chats, "inquiries": inquiry_values, "containers": containers,
        "orchestration": observer_snapshot(world),
        "quotes": [quote_dict(value) for value in quotes], "reservations": [reservation_dict(value) for value in reservations],
        "bookings": [booking_dict(value) for value in bookings],
        "estimates": [estimate_dict(value) for value in FulfilmentEstimate.objects.filter(run_id=run).order_by("created_at", "id")],
        "activities": activities,
    }

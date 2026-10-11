import uuid

from django.db import models
from django.db.models import Q

from core.models import TimestampedModel


def new_id():
    return str(uuid.uuid4())


class World(TimestampedModel):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1)
    run_id = models.UUIDField(default=uuid.uuid4)
    now = models.DateTimeField()
    scenario_id = models.CharField(max_length=32)
    revision = models.PositiveBigIntegerField(default=1)
    allocation_revision = models.PositiveBigIntegerField(default=1)
    review_required = models.BooleanField(default=False)
    policy = models.JSONField(default=dict)
    provider_config = models.JSONField(default=dict)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(id=1), name="singleton_world")]


class RunRecord(TimestampedModel):
    id = models.CharField(primary_key=True, max_length=64, default=new_id, editable=False)
    run_id = models.UUIDField(db_index=True)

    class Meta:
        abstract = True


class Chat(RunRecord):
    shipper = models.CharField(max_length=160)


class Inquiry(RunRecord):
    chat = models.OneToOneField(Chat, on_delete=models.CASCADE, related_name="inquiry")
    volume = models.DecimalField(max_digits=12, decimal_places=3, null=True)
    origin = models.CharField(max_length=120, blank=True)
    destination = models.CharField(max_length=120, blank=True)
    pickup_zone = models.CharField(max_length=40, default="Z1")
    cargo_ready_at = models.DateTimeField(null=True)
    latest_delivery_at = models.DateTimeField(null=True)
    response_due_at = models.DateTimeField(null=True)
    budget_minor = models.PositiveBigIntegerField(null=True)
    waitlist_opt_in = models.BooleanField(default=False)
    status = models.CharField(max_length=16, default="open")
    summary = models.TextField(blank=True)
    closed_reason = models.CharField(max_length=120, blank=True)
    revision = models.PositiveBigIntegerField(default=1)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(volume__isnull=True) | Q(volume__gt=0), name="positive_inquiry_volume")]


class ContainerDeparture(RunRecord):
    route = models.CharField(max_length=120)
    origin = models.CharField(max_length=120)
    destination = models.CharField(max_length=120)
    capacity = models.DecimalField(max_digits=12, decimal_places=3)
    cutoff_at = models.DateTimeField()
    departure_at = models.DateTimeField()
    arrival_at = models.DateTimeField()
    committed_transport_minor = models.PositiveBigIntegerField(default=0)
    status = models.CharField(max_length=16, default="open")
    revision = models.PositiveBigIntegerField(default=1)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(capacity__gt=0), name="positive_container_capacity")]


class FulfilmentEstimate(RunRecord):
    inquiry = models.ForeignKey(Inquiry, on_delete=models.CASCADE, related_name="estimates")
    container = models.ForeignKey(ContainerDeparture, on_delete=models.CASCADE, related_name="estimates")
    inquiry_revision = models.PositiveBigIntegerField()
    container_revision = models.PositiveBigIntegerField()
    status = models.CharField(max_length=16)
    warehouse_arrival_at = models.DateTimeField(null=True)
    confirm_by_at = models.DateTimeField(null=True)
    collection_minor = models.PositiveBigIntegerField(null=True)
    handling_minor = models.PositiveBigIntegerField(null=True)
    other_minor = models.PositiveBigIntegerField(null=True)
    revision = models.PositiveBigIntegerField(default=1)
    observed_at = models.DateTimeField()
    source_event_ids = models.JSONField(default=list)
    history = models.JSONField(default=list)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["inquiry", "container"], name="one_provider_estimate")]


class Proposal(RunRecord):
    inquiry = models.ForeignKey(Inquiry, on_delete=models.CASCADE, related_name="proposals")
    container = models.ForeignKey(ContainerDeparture, on_delete=models.CASCADE, related_name="proposals")
    estimate = models.ForeignKey(FulfilmentEstimate, on_delete=models.CASCADE, null=True)
    inquiry_revision = models.PositiveBigIntegerField()
    container_revision = models.PositiveBigIntegerField()
    estimate_revision = models.PositiveBigIntegerField(null=True)
    feasible = models.BooleanField(default=False)
    complete = models.BooleanField(default=False)
    reasons = models.JSONField(default=list)
    price_minor = models.PositiveBigIntegerField(null=True)
    cost_minor = models.PositiveBigIntegerField(null=True)
    contribution_minor = models.BigIntegerField(null=True)
    summary = models.TextField(blank=True)
    revision = models.PositiveBigIntegerField(default=1)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["inquiry", "container"], name="one_current_proposal")]


class Quote(RunRecord):
    inquiry = models.ForeignKey(Inquiry, on_delete=models.CASCADE, related_name="quotes")
    container = models.ForeignKey(ContainerDeparture, on_delete=models.CASCADE, related_name="quotes")
    estimate = models.ForeignKey(FulfilmentEstimate, on_delete=models.CASCADE)
    inquiry_revision = models.PositiveBigIntegerField()
    container_revision = models.PositiveBigIntegerField()
    estimate_revision = models.PositiveBigIntegerField()
    proposal_revision = models.PositiveBigIntegerField()
    volume = models.DecimalField(max_digits=12, decimal_places=3)
    price_minor = models.PositiveBigIntegerField()
    terms = models.JSONField()
    cost_snapshot = models.JSONField()
    issued_at = models.DateTimeField()
    valid_until = models.DateTimeField()
    status = models.CharField(max_length=16, default="sent")


class Reservation(RunRecord):
    quote = models.ForeignKey(Quote, on_delete=models.CASCADE, related_name="reservations")
    inquiry = models.ForeignKey(Inquiry, on_delete=models.CASCADE, related_name="reservations")
    container = models.ForeignKey(ContainerDeparture, on_delete=models.CASCADE, related_name="reservations")
    volume = models.DecimalField(max_digits=12, decimal_places=3)
    held_at = models.DateTimeField()
    expires_at = models.DateTimeField()
    status = models.CharField(max_length=16, default="active")
    status_changed_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["inquiry"], condition=Q(status="active"), name="one_active_hold_per_inquiry"),
            models.CheckConstraint(condition=Q(volume__gt=0), name="positive_reservation_volume"),
        ]


class Message(RunRecord):
    chat = models.ForeignKey(Chat, on_delete=models.CASCADE, related_name="messages")
    sender = models.CharField(max_length=16)
    text = models.TextField()
    received_at = models.DateTimeField()
    sequence = models.PositiveBigIntegerField()
    processed = models.BooleanField(default=False)
    processed_at = models.DateTimeField(null=True)
    interpretation = models.CharField(max_length=24, default="pending")
    source = models.CharField(max_length=16, default="customer")
    quote = models.ForeignKey(Quote, on_delete=models.SET_NULL, null=True, blank=True)
    reservation = models.ForeignKey(Reservation, on_delete=models.SET_NULL, null=True, blank=True)

    class Meta:
        ordering = ["sequence"]
        constraints = [models.UniqueConstraint(fields=["chat", "sequence"], name="message_chat_sequence")]


class Booking(RunRecord):
    inquiry = models.ForeignKey(Inquiry, on_delete=models.CASCADE, related_name="bookings", null=True)
    quote = models.ForeignKey(Quote, on_delete=models.CASCADE, null=True)
    reservation = models.OneToOneField(Reservation, on_delete=models.CASCADE, related_name="booking", null=True)
    acceptance_message = models.OneToOneField(Message, on_delete=models.SET_NULL, null=True, related_name="accepted_booking")
    shipper = models.CharField(max_length=160)
    container = models.ForeignKey(ContainerDeparture, on_delete=models.CASCADE, related_name="bookings")
    volume = models.DecimalField(max_digits=12, decimal_places=3)
    price_minor = models.PositiveBigIntegerField()
    confirmed_at = models.DateTimeField()
    status = models.CharField(max_length=16, default="confirmed")
    cancelled_at = models.DateTimeField(null=True)
    cancellation_event_id = models.PositiveBigIntegerField(null=True)
    provenance = models.JSONField(default=dict)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(volume__gt=0), name="positive_booking_volume")]


class Activity(RunRecord):
    inquiry_id = models.CharField(max_length=64, null=True)
    container_id = models.CharField(max_length=64, null=True)
    at = models.DateTimeField()
    kind = models.CharField(max_length=16)
    title = models.CharField(max_length=240)
    detail = models.TextField()
    source = models.CharField(max_length=16)
    evidence = models.JSONField(default=dict)

    class Meta:
        ordering = ["created_at", "id"]


class Event(TimestampedModel):
    run_id = models.UUIDField(db_index=True)
    kind = models.CharField(max_length=80)
    inquiry_id = models.CharField(max_length=64, null=True)
    payload = models.JSONField(default=dict)
    dispatched_at = models.DateTimeField(null=True, db_index=True)

    class Meta:
        ordering = ["id"]
        indexes = [models.Index(fields=["run_id", "dispatched_at", "id"], name="freight_event_dispatch")]


class CommandReceipt(TimestampedModel):
    run_id = models.UUIDField()
    command_id = models.UUIDField()
    operation = models.CharField(max_length=80)
    fingerprint = models.CharField(max_length=64)
    result = models.JSONField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["run_id", "command_id"], name="idempotent_command")]

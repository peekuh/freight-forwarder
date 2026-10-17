from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from ninja import Schema
from pydantic import Field


class Command(Schema):
    runId: UUID
    commandId: UUID


class CreateChat(Command):
    shipper: str | None = Field(default=None, max_length=160)


class SubmitMessage(Command):
    text: str = Field(min_length=1, max_length=20000)


class UpdateEstimate(Command):
    status: Literal["provisional", "confirmed", "unavailable"] | None = None
    warehouseArrivalAt: datetime | None = None
    confirmByAt: datetime | None = None
    collectionMinor: int | None = Field(default=None, ge=0)
    handlingMinor: int | None = Field(default=None, ge=0)
    otherMinor: int | None = Field(default=None, ge=0)


class UpdateContainer(Command):
    cutoffAt: datetime | None = None
    departureAt: datetime | None = None
    arrivalAt: datetime | None = None


class AdvanceClock(Command):
    minutes: int = Field(gt=0, strict=True)


class ResetWorld(Command):
    scenarioId: Literal["competition", "recovery", "booked", "collection-delay"]


class ActionResult(Schema):
    ok: Literal[True]
    message: str
    entityId: str | None = None
    runId: str
    revision: int


class ErrorResponse(Schema):
    ok: Literal[False]
    code: str
    message: str


class AgentStatus(Schema):
    configured: bool
    workerOnline: bool
    model: str
    lastError: str | None


class MessageOut(Schema):
    id: str
    sender: Literal["shipper", "forwarder"]
    text: str
    at: str
    quoteId: str | None = None
    reservationId: str | None = None
    bookingId: str | None = None
    source: Literal["customer", "agent", "system", "seed"]


class ChatOut(Schema):
    id: str
    shipper: str
    inquiryId: str | None
    messages: list[MessageOut]


class InquiryOut(Schema):
    id: str
    chatId: str
    shipper: str
    volume: float | None
    origin: str | None
    destination: str | None
    status: Literal["open", "waitlisted", "quoted", "reserved", "booked", "closed"]
    containerId: str | None
    summary: str
    responseDueAt: str | None = None
    agentState: Literal["idle", "working", "waiting", "error"]
    waitingReason: str | None = None


class ContainerOut(Schema):
    id: str
    route: str
    origin: str
    destination: str
    capacity: float
    booked: float
    reserved: float
    available: float
    cutoffAt: str
    departureAt: str
    arrivalAt: str
    status: Literal["open", "closed", "departed"]


class QuoteOut(Schema):
    id: str
    inquiryId: str
    chatId: str
    shipper: str
    containerId: str
    origin: str
    destination: str
    volume: float
    priceMinor: int
    issuedAt: str
    validUntil: str
    departureAt: str
    arrivalAt: str
    status: Literal["sent", "superseded", "withdrawn"]


class ReservationOut(Schema):
    id: str
    quoteId: str
    inquiryId: str
    chatId: str
    shipper: str
    containerId: str
    volume: float
    createdAt: str
    expiresAt: str
    status: Literal["active", "converted", "released", "expired"]


class BookingOut(Schema):
    id: str
    inquiryId: str | None
    shipper: str
    containerId: str
    volume: float
    priceMinor: int
    status: Literal["confirmed", "cancelled"]
    quoteId: str | None = None
    reservationId: str | None = None


class EstimateOut(Schema):
    id: str
    inquiryId: str
    containerId: str
    status: Literal["provisional", "confirmed", "unavailable"]
    warehouseArrivalAt: str | None
    confirmByAt: str | None
    collectionMinor: int | None
    handlingMinor: int | None
    otherMinor: int | None
    revision: int


class ActivityOut(Schema):
    id: str
    inquiryId: str | None
    containerId: str | None = None
    at: str
    kind: Literal["evidence", "decision", "action"]
    title: str
    detail: str
    source: Literal["seed", "system", "agent", "operator"]


class ObserverRestriction(Schema):
    inquiryId: str
    containerId: str | None
    action: Literal["wait", "needs_evidence"]
    reason: str


class ObserverPolicyChange(Schema):
    inquiryId: str
    containerId: str | None
    action: Literal["wait", "needs_evidence", "cleared"]


class ObserverSignalBase(Schema):
    id: str
    at: str | None
    observedAt: str


class ObserverEventReceived(ObserverSignalBase):
    kind: Literal["event_received"]
    eventKind: str
    inquiryId: str | None
    status: Literal["queued", "running", "done", "error"]


class ObserverPolicyPublished(ObserverSignalBase):
    kind: Literal["policy_published"]
    changes: list[ObserverPolicyChange]


class ObserverNoticeSent(ObserverSignalBase):
    kind: Literal["notice_sent"]
    inquiryId: str
    instruction: str
    status: Literal["queued", "running", "done", "error"]


ObserverSignal = Annotated[
    ObserverEventReceived | ObserverPolicyPublished | ObserverNoticeSent,
    Field(discriminator="kind"),
]


class ObserverSnapshot(Schema):
    status: Literal["idle", "working", "waiting", "error", "cancelled", "not_started"]
    waitingReason: str | None
    restrictions: list[ObserverRestriction]
    signals: list[ObserverSignal]


class WorldSnapshot(Schema):
    runId: str
    revision: int
    allocationRevision: int
    scenarioId: Literal["competition", "recovery", "booked", "collection-delay"]
    now: str
    agentStatus: AgentStatus
    orchestration: ObserverSnapshot
    chats: list[ChatOut]
    inquiries: list[InquiryOut]
    containers: list[ContainerOut]
    quotes: list[QuoteOut]
    reservations: list[ReservationOut]
    bookings: list[BookingOut]
    estimates: list[EstimateOut]
    activities: list[ActivityOut]

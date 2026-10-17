import asyncio
import json
from http import HTTPStatus

from asgiref.sync import sync_to_async
from django.http import StreamingHttpResponse
from ninja import Router, Status

from . import schemas, services
from .observer import orchestration_revision

router = Router(tags=["Freight world"])
ERRORS = {
    HTTPStatus.BAD_REQUEST: schemas.ErrorResponse,
    HTTPStatus.NOT_FOUND: schemas.ErrorResponse,
    HTTPStatus.CONFLICT: schemas.ErrorResponse,
    HTTPStatus.UNPROCESSABLE_ENTITY: schemas.ErrorResponse,
    HTTPStatus.SERVICE_UNAVAILABLE: schemas.ErrorResponse,
}
ACTION_RESPONSES = {HTTPStatus.OK: schemas.ActionResult, **ERRORS}


@router.get("/state", response={HTTPStatus.OK: schemas.WorldSnapshot, **ERRORS})
def state(request):
    return Status(HTTPStatus.OK, services.snapshot())


@router.post("/chats", response=ACTION_RESPONSES, exclude_none=True)
def create_chat(request, payload: schemas.CreateChat):
    return Status(HTTPStatus.OK, services.create_chat(payload.runId, payload.commandId, payload.shipper))


@router.post("/chats/{chat_id}/messages", response=ACTION_RESPONSES, exclude_none=True)
def submit_message(request, chat_id: str, payload: schemas.SubmitMessage):
    return Status(HTTPStatus.OK, services.receive_message(payload.runId, chat_id, payload.text, payload.commandId))


@router.post("/bookings/{booking_id}/cancel", response=ACTION_RESPONSES, exclude_none=True)
def cancel_booking(request, booking_id: str, payload: schemas.Command):
    return Status(HTTPStatus.OK, services.cancel_booking(payload.runId, booking_id, payload.commandId))


@router.patch("/estimates/{estimate_id}", response=ACTION_RESPONSES, exclude_none=True)
def update_estimate(request, estimate_id: str, payload: schemas.UpdateEstimate):
    changes = payload.model_dump(exclude_unset=True, exclude={"runId", "commandId"})
    return Status(HTTPStatus.OK, services.update_estimate(payload.runId, estimate_id, payload.commandId, changes))


@router.patch("/containers/{container_id}", response=ACTION_RESPONSES, exclude_none=True)
def update_container(request, container_id: str, payload: schemas.UpdateContainer):
    changes = payload.model_dump(exclude_unset=True, exclude={"runId", "commandId"})
    return Status(HTTPStatus.OK, services.update_container(payload.runId, container_id, payload.commandId, changes))


@router.post("/clock/advance", response=ACTION_RESPONSES, exclude_none=True)
def advance_clock(request, payload: schemas.AdvanceClock):
    return Status(HTTPStatus.OK, services.advance_clock(payload.runId, payload.commandId, payload.minutes))


@router.post("/reset", response=ACTION_RESPONSES, exclude_none=True)
def reset_world(request, payload: schemas.ResetWorld):
    return Status(HTTPStatus.OK, services.reset_world(payload.runId, payload.commandId, payload.scenarioId))


def _revision():
    world = services.get_world()
    return {
        "runId": str(world.run_id), "revision": world.revision,
        "orchestrationRevision": orchestration_revision(world.run_id),
    }


def _sse(event, data):
    return f"event: {event}\ndata: {json.dumps(data, separators=(',', ':'))}\n\n"


@router.get("/events/stream", response=None)
async def events_stream(request):
    initial = await sync_to_async(_revision, thread_sensitive=True)()

    async def stream():
        previous = initial
        heartbeat_ticks = 0
        yield _sse("state", initial)
        while True:
            await asyncio.sleep(1)
            current = await sync_to_async(_revision, thread_sensitive=True)()
            if current != previous:
                yield _sse("state", current)
                previous = current
            heartbeat_ticks += 1
            if heartbeat_ticks >= 15:
                yield _sse("heartbeat", {})
                heartbeat_ticks = 0

    # Async generator is native ASGI streaming: disconnect cancellation closes it,
    # no database transaction or lock survives across a yield/sleep.
    response = StreamingHttpResponse(stream(), content_type="text/event-stream")
    response["Cache-Control"] = "no-cache, no-transform"
    response["X-Accel-Buffering"] = "no"
    return response

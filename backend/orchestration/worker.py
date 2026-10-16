"""A bounded concurrent worker; LangGraph owns conversations and checkpoint recovery."""

import json
from concurrent.futures import ThreadPoolExecutor
from threading import Event as StopEvent

import psycopg
from psycopg.conninfo import make_conninfo
from django.conf import settings
from django.db import close_old_connections, connections
from django.utils import timezone
from langchain_core.messages import HumanMessage
from langgraph.checkpoint.postgres import PostgresSaver

from core.errors import DomainError
from freight import services
from orchestration.graphs import build_graph
from orchestration.models import AgentSession, WorkItem
from orchestration.runtime import (
    check_run, claim_work, dispatch_events, finish_work, heartbeat, recover_work, session_for,
)
from orchestration.telemetry import shutdown_tracing, trace_session

# A single dispatcher owns recovery. Enquiry model invocations still run concurrently.
WORKER_LOCK = 744613208


def postgres_connection_string():
    database = settings.DATABASES["default"]
    values = {"dbname": database["NAME"]}
    for field, parameter in [("USER", "user"), ("PASSWORD", "password"), ("HOST", "host"), ("PORT", "port")]:
        if database.get(field):
            values[parameter] = str(database[field])
    # Django pool configuration is not a libpq connection parameter.
    values.update({key: value for key, value in database.get("OPTIONS", {}).items() if key not in {"pool", "assume_role", "isolation_level", "server_side_binding"}})
    return make_conninfo(**values)


def safe_error(error):
    text = f"{type(error).__name__}: {error}"
    if settings.OPENAI_BASE_URL:
        text = text.replace(settings.OPENAI_BASE_URL, "[provider endpoint]")
    for secret in [getattr(settings, "OPENAI_API_KEY", ""), settings.DATABASES["default"].get("PASSWORD", "")]:
        if secret:
            text = text.replace(str(secret), "[redacted]")
    return text[:1800]


def progress(session, title, detail, kind="decision"):
    try:
        services.record_progress(run_id=session.run_id, inquiry_id=session.inquiry_id, title=title, detail=detail, kind=kind)
    except DomainError as error:
        if error.code != "stale_run":
            raise


def model_delivery(item):
    """Deliver operational work without forwarding private policy summaries or event bodies."""
    if item.session.kind == AgentSession.Kind.INQUIRY:
        instruction = item.payload.get("instruction") if item.payload.get("kind") == "orchestrator.notice" else None
        return {
            "kind": item.payload.get("kind", "business.update"),
            "eventId": str(item.event_id) if item.event_id is not None else None,
            "inquiryId": item.session.inquiry_id,
            "instruction": instruction or (
                "An update is addressed to this enquiry. Read current own requirements, "
                "transcript, evidence and operational policy. Investigation and assessment "
                "refresh do not require permission to reserve space. A notice never grants "
                "capacity or overrides domain checks."
            ),
        }
    return item.payload


def execute_work(item, connection_string):
    close_old_connections()
    session = item.session
    try:
        check_run(session.run_id)
        progress(session, "Agent started", f"{session.kind} is processing durable work {item.id}.")
        with trace_session(session), PostgresSaver.from_conn_string(connection_string) as checkpointer:
            # The session lock survives dispatcher-connection loss; another recovery owner
            # cannot invoke this same native thread while its previous invocation still runs.
            checkpointer.conn.execute("SELECT pg_advisory_lock(hashtextextended(%s, 0))", (session.thread_id,))
            check_run(session.run_id)
            graph = build_graph(session, checkpointer)
            config = {"configurable": {"thread_id": session.thread_id}, "recursion_limit": 64}
            checkpoint = checkpointer.get_tuple(config)
            # Only the native engine knows whether input/pending writes still need a step.
            # A live StateSnapshot.next may be empty before its successor has been scheduled.
            result = graph.invoke(None, config, durability="sync") if checkpoint is not None else {}
            check_run(session.run_id)
            completed_id = result.get("work_id")
            if completed_id and completed_id != item.id:
                WorkItem.objects.filter(pk=completed_id, session=session).update(status="done", updated_at=timezone.now())
            if completed_id != item.id:
                result = graph.invoke({
                    "work_id": item.id,
                    "waiting_reason": "",
                    "customer_message_emitted": False,
                    "messages": [HumanMessage(
                        id=f"work-{item.id}",
                        content="A durable business delivery arrived. Read fresh context and act only on current facts.\n" + json.dumps(model_delivery(item)),
                    )],
                }, config, durability="sync")
            # A completed checkpoint for this item closes the graph->inbox crash window.
            check_run(session.run_id)
            waiting = result.get("waiting_reason", "")
        finish_work(item, waiting_reason=waiting)
        progress(session, "Agent waiting" if waiting else "Agent turn completed", waiting or "Current durable delivery has been processed.")
    except Exception as error:
        stale = isinstance(error, DomainError) and error.code == "stale_run"
        if not stale:
            try:
                check_run(session.run_id)
            except DomainError:
                stale = True
        message = "" if stale else safe_error(error)
        finish_work(item, error=message, stale=stale)
        if not stale:
            progress(session, "Agent error", message)
    finally:
        connections.close_all()


def run_worker(stop: StopEvent, max_concurrency: int, retry_errors=False):
    """Keep short DB claims separate from long-running model calls and native checkpoints."""
    connection_string = postgres_connection_string()
    with psycopg.connect(connection_string, autocommit=True) as ownership:
        locked = ownership.execute("SELECT pg_try_advisory_lock(%s)", (WORKER_LOCK,)).fetchone()[0]
        if not locked:
            raise RuntimeError("Another run_agents dispatcher is already online for this database.")
        with PostgresSaver.from_conn_string(connection_string) as checkpointer:
            checkpointer.setup()
        world = services.get_world()
        run_id = world.run_id
        recover_work(run_id, retry_errors=retry_errors)
        session = session_for(run_id)
        heartbeat(run_id)
        progress(session, "Agent worker online", "Native LangGraph worker is recovering the durable inbox and listening for committed events.")
        futures = set()
        try:
            with ThreadPoolExecutor(max_workers=max_concurrency, thread_name_prefix="freight-agent") as executor:
                while not stop.is_set():
                    # Also proves this connection still owns the exclusive recovery lock.
                    ownership.execute("SELECT 1")
                    world = services.get_world()
                    if world.run_id != run_id:
                        run_id = world.run_id
                        recover_work(run_id, retry_errors=retry_errors)
                        session = session_for(run_id)
                        heartbeat(run_id)
                        progress(session, "Agent worker online", "Reset world is isolated from the previous run; its durable inbox is online.")
                    dispatch_events()
                    heartbeat(run_id)
                    finished = {future for future in futures if future.done()}
                    for future in finished:
                        # Infrastructure failures are surfaced rather than silently losing a thread.
                        future.result()
                    futures.difference_update(finished)
                    while len(futures) < max_concurrency:
                        item = claim_work(run_id)
                        if item is None:
                            break
                        futures.add(executor.submit(execute_work, item, connection_string))
                    stop.wait(0.5)
        finally:
            try:
                AgentSession.objects.filter(run_id=run_id, kind="orchestrator").update(heartbeat_at=None)
                progress(session, "Agent worker offline", "The durable inbox is retained; restart run_agents to resume queued work.")
            finally:
                shutdown_tracing()

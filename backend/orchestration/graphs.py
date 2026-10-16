"""Native LangGraph conversation state and tool execution, persisted by PostgresSaver."""

import json
import os
from decimal import Decimal
from typing import Any, Literal, TypedDict
from uuid import NAMESPACE_URL, uuid5

# This demo never exports customer conversations to an unsolicited tracing service.
os.environ["LANGSMITH_TRACING"] = "false"
os.environ["LANGCHAIN_TRACING_V2"] = "false"
os.environ["LANGCHAIN_TRACING"] = "false"

from django.conf import settings
from django.db import transaction
from langchain_core.messages import SystemMessage, ToolMessage
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode, ToolRuntime, tools_condition
from langgraph.types import Command
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from core.errors import DomainError
from freight import services
from freight.models import CommandReceipt, Inquiry
from orchestration import prompts
from orchestration.models import AgentSession
from orchestration.runtime import addressed_notices, check_run, delivery_message, notice_frontier, notify_inquiry


class RequirementsPatch(BaseModel):
    """Only newly supplied customer constraints; omission preserves the existing value."""

    model_config = ConfigDict(extra="forbid")

    volume: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=3, description="Shipment volume in cubic metres explicitly supplied or amended by the customer.")
    origin: str | None = Field(default=None, min_length=1, description="Customer-supplied origin place name. Use the current endpoint's canonical label when the customer unambiguously names that same place; shipping-service qualifiers are not part of a place name. Never substitute a different place merely because it is available.")
    destination: str | None = Field(default=None, min_length=1, description="Customer-supplied destination place name. Use the current endpoint's canonical label when unambiguous; generic warehouse/port delivery describes service, not a different destination. Preserve truly unsupported places and clarify specific facility constraints.")
    pickupZone: str | None = Field(default=None, min_length=1, description="Customer-supplied pickup zone. Omit when unspecified rather than replacing the existing/default zone.")
    cargoReadyAt: AwareDatetime | None = Field(default=None, description="UTC time cargo is ready for collection, from actual customer evidence. Never infer arbitrary readiness.")
    latestDeliveryAt: AwareDatetime | None = Field(default=None, description="Latest acceptable ARRIVAL at the destination warehouse. This is a shipment delivery deadline, NOT a deadline to receive a quote or capacity answer.")
    responseDueAt: AwareDatetime | None = Field(default=None, description="Customer's deadline to RECEIVE A QUOTE/OFFER/FIRM CAPACITY ANSWER. Record a newly supplied answer-by constraint even if currently blocked, waitlisted, already quoted, or unable to reserve. Distinct from latestDeliveryAt.")
    budgetMinor: int | None = Field(default=None, ge=0, description="Explicit customer budget in integer USD cents; never invent willingness to pay.")
    waitlistOptIn: bool | None = Field(default=None, description="Actual customer consent or withdrawal of consent to future waiting-list contact.")
    status: Literal["open", "waitlisted", "closed"] | None = Field(default=None, description="Customer-supported lifecycle change only: waiting requires opt-in, closed requires withdrawal; do not set quoted/reserved/booked here.")


class AllocationDecision(BaseModel):
    """The existing domain policy contract; commercial judgment stays with the model."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    inquiryId: str = Field(min_length=1, description="Existing enquiry addressed by this decision.")
    containerId: str | None = Field(default=None, min_length=1, description="Concrete departure for a new allow; may be omitted for enquiry-wide waiting.")
    action: Literal["allow", "wait", "needs_evidence"]
    reason: str = Field(min_length=1, description="Private allocation explanation, including any reconsideration conditions; never a customer instruction.")
    revisitAt: AwareDatetime | None = Field(default=None, description="Optional future simulation time for reconsideration, respecting quote and customer deadlines.")


class InquiryNotice(BaseModel):
    """Recipient-specific work, separate from private allocation rationale."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    inquiry_id: str = Field(min_length=1, description="Existing enquiry whose handler needs this operational update.")
    instruction: str = Field(min_length=1, description="Actionable guidance for this handler: what changed, which own sources to re-fetch, and what to do before waiting. Do not include other customers' identities, prices, costs, margins or comparative allocation rationale.")


class ReviewBasis(TypedDict):
    allocation_revision: int
    notice_frontier: int


class FreightState(MessagesState):
    work_id: int
    waiting_reason: str
    current_context: dict[str, Any]
    context_revision: int
    customer_message_emitted: bool
    context_basis: ReviewBasis
    reviewed_basis: ReviewBasis


def after_tools(state: FreightState):
    """A native waiting update terminates the turn, regardless of the model's next choice."""
    return END if state.get("waiting_reason") else "context"


def command_id(session, runtime, operation):
    return str(uuid5(NAMESPACE_URL, f"{session.thread_id}:{runtime.tool_call_id}:{operation}"))


def domain_call(fn, **kwargs):
    try:
        return {"ok": True, "result": fn(**kwargs)}
    except DomainError as error:
        if error.code == "stale_run":
            raise
        return {"ok": False, "code": error.code, "message": error.message}


def customer_tool_result(result, runtime, tool_name):
    """Native per-work state records successful delivery, so terminal text is not duplicated."""
    if result.get("ok"):
        return Command(update={
            "customer_message_emitted": True,
            "messages": [ToolMessage(
                content=json.dumps(result), tool_call_id=runtime.tool_call_id, name=tool_name,
            )],
        })
    return result


# These typed domain outcomes require new evidence/input/world events, not another model retry.
RESERVATION_WAIT_ERRORS = frozenset({
    "allocation_review", "allocation_restricted", "insufficient_capacity",
    "unconfirmed_evidence", "fresh_interest_required",
})


def load_agent_context(session, state):
    """Facts and the recipient's immutable notice frontier share one World-locked read."""
    with transaction.atomic():
        world = services._lock_world(session.run_id)
        current = services.get_agent_context(run_id=session.run_id, inquiry_id=session.inquiry_id)
        notices, frontier = addressed_notices(session, state.get("context_basis", {}).get("notice_frontier", 0))
        basis = {"allocation_revision": world.allocation_revision, "notice_frontier": frontier}
        return {
            "current_context": current, "context_revision": world.revision,
            "context_basis": basis, "messages": [delivery_message(item) for item in notices],
        }


def make_tools(session):
    run_id = session.run_id
    inquiry_id = session.inquiry_id

    @tool
    def wait_for_event(reason: str, runtime: ToolRuntime) -> Command:
        """Record a specific event/evidence/customer-input waiting condition and finish this turn."""
        check_run(run_id)
        return Command(update={
            "waiting_reason": reason,
            "messages": [ToolMessage(content=json.dumps({"ok": True, "waitingFor": reason}), tool_call_id=runtime.tool_call_id)],
        })

    @tool
    def record_progress(title: str, detail: str, kind: Literal["decision", "evidence", "action"] = "decision") -> dict:
        """Publish a concise factual observer explanation, not hidden reasoning; no allocation review."""
        return domain_call(services.record_progress, run_id=run_id, inquiry_id=inquiry_id, title=title, detail=detail, kind=kind)

    if session.kind == AgentSession.Kind.ORCHESTRATOR:
        @tool
        def publish_policy(expected_revision: int, decisions: list[AllocationDecision], summary: str, notifications: list[InquiryNotice], runtime: ToolRuntime) -> dict:
            """Atomically publish allocation policy and recipient-specific operational tasks.

            A decision is {inquiryId, containerId|null, action:allow/wait/needs_evidence,
            reason, revisitAt?}; expected_revision is the reviewed allocationRevision.
            Decisions and summary are PRIVATE allocation rationale. notifications contains
            {inquiry_id, instruction} for each selected handler. A stale assessment notice
            must explicitly ask it to re-fetch evidence with prepare_options before waiting;
            investigation needs no allocation permission. Send allowed handlers instructions
            to act on current policy. Never copy comparative rationale into instructions.
            Policy permission itself holds no space, and quoting needs no policy approval.
            """
            def publish_and_notify():
                with transaction.atomic():
                    world = services._lock_world(run_id)
                    previous = world.policy.get("decisions", [])
                    policy = services.publish_policy(run_id=run_id, expected_revision=expected_revision, decisions=[decision.model_dump(mode="json", exclude_unset=True) for decision in decisions], summary=summary)
                    recipients = {notice.inquiry_id for notice in notifications}
                    unheld = set(Inquiry.objects.filter(run_id=run_id, status__in=["open", "quoted", "waitlisted"]).exclude(
                        reservations__status="active",
                    ).exclude(bookings__status="confirmed").values_list("id", flat=True))
                    withdrawn = set()
                    for prior in previous:
                        if prior["action"] != "allow" or prior["inquiryId"] not in unheld:
                            continue
                        applicable = [entry for entry in policy["decisions"] if entry["inquiryId"] == prior["inquiryId"] and entry.get("containerId") in (None, prior.get("containerId"))]
                        if not applicable or any(entry["action"] != "allow" for entry in applicable):
                            withdrawn.add(prior["inquiryId"])
                    if withdrawn - recipients:
                        raise DomainError("missing_notifications", "Withdrawing unheld reservation permission requires an addressed operational instruction for each affected enquiry.", status=400)
                    recipients = set()
                    notices = []
                    for notice in notifications:
                        if notice.inquiry_id in recipients:
                            continue
                        recipients.add(notice.inquiry_id)
                        notices.append(notify_inquiry(
                            run_id=run_id, inquiry_id=notice.inquiry_id, instruction=notice.instruction,
                            deduplication_key=f"{run_id}:policy:{command_id(session, runtime, 'policy')}:{notice.inquiry_id}",
                        ))
                    return {**policy, "notifications": notices}

            return domain_call(publish_and_notify)

        @tool("notify_inquiry")
        def addressed_notice(inquiry_id: str, instruction: str, runtime: ToolRuntime) -> dict:
            """Send actionable operational guidance to one selected enquiry handler.

            Explain the own source/change and needed investigation. Refreshing assessments
            is allowed even while reservation policy says wait. No other-customer rationale.
            """
            return domain_call(
                notify_inquiry, run_id=run_id, inquiry_id=inquiry_id, instruction=instruction,
                deduplication_key=f"{run_id}:notice:{command_id(session, runtime, 'notice')}",
            )

        return [publish_policy, addressed_notice, record_progress, wait_for_event]

    @tool
    def update_requirements(message_ids: list[str], changes: RequirementsPatch, summary: str, interpretation: Literal["requirements", "quote_acceptance"] = "requirements") -> dict:
        """Interpret exact customer message IDs using ONLY newly supplied requirement changes.

        A greeting or question with no new shipment facts MUST use changes={}.
        Omit unknown fields; never supply empty strings, current-time dates, zero budgets,
        or false consent as placeholders. Explicit null clears a supported nullable constraint.
        Existing-hold acceptance/decline: confirm/release BEFORE marking it processed.
        Unreserved-quote acceptance: changes={}, interpretation=quote_acceptance classifies
        actual acceptance intent without booking; its durable source survives policy waiting.
        """
        return domain_call(services.update_requirements, run_id=run_id, inquiry_id=inquiry_id, message_ids=message_ids, changes=changes.model_dump(mode="json", exclude_unset=True), summary=summary, interpretation=interpretation)

    @tool
    def prepare_options() -> dict:
        """Fetch current provider evidence and assess ALL endpoint-matching departures.

        Returns supported prices, costs, contribution and feasibility reasons, including
        unsuitable options. It selects no winner and holds no capacity. Use after new
        requirements or evidence changes; unknown endpoints return no inferred options.
        """
        return domain_call(services.prepare_options, run_id=run_id, inquiry_id=inquiry_id)

    @tool
    def send_quote(container_id: str, runtime: ToolRuntime) -> dict | Command:
        """Send a real non-binding quote; no capacity hold or acceptance requirement."""
        result = domain_call(services.send_quote, run_id=run_id, inquiry_id=inquiry_id, container_id=container_id, command_id=command_id(session, runtime, "quote"))
        return customer_tool_result(result, runtime, "send_quote")

    @tool
    def reserve_space(quote_id: str, runtime: ToolRuntime, renewal_message_id: str | None = None) -> dict | Command:
        """Acquire a real temporary hold with fresh evidence and allowed policy; no quote acceptance needed.

        After an earlier expired/released hold, renewal_message_id must cite fresh customer
        interest received after its expiry/release. Never autonomously renew an expired hold.
        """
        with transaction.atomic():
            world = services._lock_world(run_id)
            reserve_command = command_id(session, runtime, "reserve")
            replay = CommandReceipt.objects.filter(run_id=run_id, command_id=reserve_command).exists()
            if not replay:
                basis = {"allocation_revision": world.allocation_revision, "notice_frontier": notice_frontier(session)}
                if runtime.state.get("reviewed_basis") != basis:
                    return Command(update={
                        "messages": [ToolMessage(
                            content=json.dumps({"ok": False, "code": "review_context_changed", "message": "No reservation was attempted. Read fresh own facts and addressed instructions, then reconsider the intended reservation."}),
                            tool_call_id=runtime.tool_call_id, name="reserve_space",
                        )],
                    })
            result = domain_call(services.reserve_space, run_id=run_id, inquiry_id=inquiry_id, quote_id=quote_id, command_id=reserve_command, renewal_message_id=renewal_message_id)
        if result.get("code") in RESERVATION_WAIT_ERRORS:
            return Command(update={
                "waiting_reason": f"{result['code']}: {result['message']}",
                "messages": [ToolMessage(
                    content=json.dumps(result), tool_call_id=runtime.tool_call_id, name="reserve_space",
                )],
            })
        return customer_tool_result(result, runtime, "reserve_space")

    @tool
    def confirm_booking(reservation_id: str, message_id: str, runtime: ToolRuntime) -> dict | Command:
        """Convert existing hold on explicit customer acceptance; receipt time controls timeliness.

        Call BEFORE update_requirements marks acceptance processed. No global review approval
        needed for this existing commitment; never invent an acceptance source message.
        """
        result = domain_call(services.confirm_booking, run_id=run_id, inquiry_id=inquiry_id, reservation_id=reservation_id, message_id=message_id, command_id=command_id(session, runtime, "book"))
        return customer_tool_result(result, runtime, "confirm_booking")

    @tool
    def release_reservation(reservation_id: str, message_id: str, runtime: ToolRuntime) -> dict | Command:
        """Release a hold only on this customer's explicit decline/withdrawal source message."""
        result = domain_call(services.release_reservation, run_id=run_id, inquiry_id=inquiry_id, reservation_id=reservation_id, message_id=message_id, command_id=command_id(session, runtime, "release"))
        return customer_tool_result(result, runtime, "release_reservation")

    @tool
    def send_reply(text: str, runtime: ToolRuntime) -> dict | Command:
        """Persist a truthful customer reply/clarification; cannot fake quotes, holds or bookings."""
        result = domain_call(services.send_reply, run_id=run_id, inquiry_id=inquiry_id, text=text, command_id=command_id(session, runtime, "reply"))
        return customer_tool_result(result, runtime, "send_reply")

    return [update_requirements, prepare_options, send_quote,
            reserve_space, confirm_booking, release_reservation, send_reply, record_progress, wait_for_event]


def build_graph(session, checkpointer):
    tools = make_tools(session)
    model = ChatOpenAI(
        model=settings.LLM_MODEL,
        use_responses_api=True,
        output_version="responses/v1",
        reasoning={"effort": settings.LLM_REASONING_EFFORT} if settings.LLM_REASONING_EFFORT else None,
        store=False,
        include=["reasoning.encrypted_content"],
        api_key=settings.OPENAI_API_KEY,
        base_url=getattr(settings, "OPENAI_BASE_URL", None),
        timeout=90,
        max_retries=0,
    ).bind_tools(tools, parallel_tool_calls=False, strict=False)
    prompt = prompts.ORCHESTRATOR if session.kind == AgentSession.Kind.ORCHESTRATOR else prompts.INQUIRY

    def load_context(state: FreightState):
        return load_agent_context(session, state)

    def reason(state: FreightState):
        check_run(session.run_id)
        # Every actual model call gets current notices too: notice insertion need not
        # change World.revision, and an interrupted context node may be older than it looks.
        fresh = load_context(state)
        state = {**state, **fresh, "messages": add_messages(state.get("messages", []), fresh["messages"])}
        facts = SystemMessage(content=(
            "CURRENT AUTHORITATIVE DATABASE FACTS FOR THIS MODEL TURN. These override stale "
            "facts/claims in historical messages. A sent quote is NOT a commitment; only actual "
            "active reservations and confirmed bookings consume capacity. Read reviewRequired, "
            "allocationRevision, proposal evidence and policy from this snapshot, not memory.\\n"
            + json.dumps(state["current_context"])
        ))
        response = model.invoke([SystemMessage(content=prompt), *state["messages"], facts])
        check_run(session.run_id)
        return {
            "messages": [*fresh["messages"], response],
            "current_context": state["current_context"], "context_revision": state["context_revision"],
            "context_basis": state["context_basis"], "reviewed_basis": state["context_basis"],
        }

    def project_response(state: FreightState):
        if session.kind != AgentSession.Kind.INQUIRY or state.get("customer_message_emitted"):
            return {}
        text = state["messages"][-1].text.strip()
        if not text:
            return {}
        # This node projects already-generated text; it makes no additional model call.
        services.send_reply(
            run_id=session.run_id, inquiry_id=session.inquiry_id, text=text,
            command_id=str(uuid5(NAMESPACE_URL, f"{session.thread_id}:work:{state['work_id']}:terminal_reply")),
        )
        return {"customer_message_emitted": True}

    # ToolNode and tools_condition own tool dispatch/routing; no custom model/tool loop.
    builder = StateGraph(FreightState)
    builder.add_node("context", load_context)
    builder.add_node("agent", reason)
    # Native default returns argument-validation failures to the model, but raises
    # unexpected execution errors. Sparse patches must stay non-strict at the provider.
    builder.add_node("tools", ToolNode(tools))
    builder.add_node("respond", project_response)
    builder.add_edge(START, "context")
    builder.add_edge("context", "agent")
    builder.add_conditional_edges("agent", tools_condition, {"tools": "tools", END: "respond"})
    builder.add_conditional_edges("tools", after_tools, {END: END, "context": "context"})
    builder.add_edge("respond", END)
    return builder.compile(checkpointer=checkpointer)

"""Exercise real HTTP + LangGraph workflows. Requires running API/worker and a model key.

This resets the selected demo world and makes billed model calls. It never supplies
agent answers or edits allocation policy. Use --allow-reset explicitly.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta
import json
import time
import os
from pathlib import Path
import sys
from uuid import uuid4

import httpx


class NotExercised(Exception):
    """A natural timing prerequisite was missed; never relabel it as a successful scene."""


class LiveDemo:
    def __init__(self, base_url: str, timeout: float):
        self.client = httpx.Client(base_url=base_url.rstrip("/"), timeout=30)
        self.timeout = timeout
        self.run_id = ""
        self.evidence = {}

    def observe_native(self):
        """Read the worker's actual durable records; never execute a graph or alter state."""
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
        import django
        django.setup()
        from freight.models import Event, Proposal, World
        from orchestration.models import AgentSession, WorkItem
        from orchestration.worker import postgres_connection_string
        from langgraph.checkpoint.postgres import PostgresSaver

        if str(World.objects.get(pk=1).run_id) != self.run_id:
            raise AssertionError("HTTP server and native-evidence database are not the same current run.")
        threads = []
        with PostgresSaver.from_conn_string(postgres_connection_string()) as saver:
            for session in AgentSession.objects.filter(run_id=self.run_id):
                messages = []
                seen = set()
                config = {"configurable": {"thread_id": session.thread_id}}
                for saved in reversed(list(saver.list(config))):
                    values = saved.checkpoint["channel_values"]
                    for message in values.get("messages", []):
                        identity = message.id
                        if identity in seen:
                            continue
                        seen.add(identity)
                        messages.append({
                            "id": identity, "type": message.type,
                            "checkpointAt": saved.checkpoint["ts"],
                            "toolCalls": getattr(message, "tool_calls", []),
                            "toolCallId": getattr(message, "tool_call_id", None),
                            "content": message.text if message.type == "ai" else message.content,
                            "modelMetadata": {key: value for key, value in getattr(message, "response_metadata", {}).items() if key in ("model_name", "model_provider", "id", "finish_reason")},
                            "reviewedBasis": values.get("reviewed_basis") if message.type == "ai" else None,
                            "ownContext": {key: value for key, value in values.get("current_context", {}).items() if key in ("policy", "proposals", "quotes", "estimates", "allocationRevision")} if message.type == "ai" and session.inquiry_id else None,
                            "allocationContext": {key: value for key, value in values.get("current_context", {}).items() if key in ("inquiries", "proposals", "estimates", "allocationRevision")} if message.type == "ai" and session.inquiry_id is None else None,
                        })
                threads.append({"inquiryId": session.inquiry_id, "messages": messages})
        self.evidence = {
            "runId": self.run_id,
            "events": list(Event.objects.filter(run_id=self.run_id).order_by("id").values("id", "kind", "inquiry_id", "created_at", "payload")),
            "notices": list(WorkItem.objects.filter(session__run_id=self.run_id, payload__kind="orchestrator.notice").order_by("id").values("id", "session__inquiry_id", "created_at", "payload", "status")),
            "proposals": list(Proposal.objects.filter(run_id=self.run_id).values("inquiry_id", "container_id", "price_minor", "cost_minor", "contribution_minor", "revision", "estimate_revision")),
            "threads": threads,
        }
        return self.evidence

    def state(self):
        response = self.client.get("/api/state")
        response.raise_for_status()
        return response.json()

    def action(self, path, data=None, method="POST"):
        payload = {"runId": self.run_id, "commandId": str(uuid4()), **(data or {})}
        response = self.client.request(method, "/api" + path, json=payload)
        if response.is_error:
            raise AssertionError(f"{method} {path}: {response.status_code} {response.text}")
        result = response.json()
        if not result.get("ok"):
            raise AssertionError(result)
        self.run_id = result.get("runId", self.run_id)
        return result

    def reset(self, scenario):
        self.run_id = self.state()["runId"]
        self.action("/reset", {"scenarioId": scenario})
        state = self.state()
        assert state["runId"] == self.run_id
        return state

    def wait(self, description, predicate):
        deadline = time.monotonic() + self.timeout
        state = None
        while time.monotonic() < deadline:
            state = self.state()
            if state["runId"] != self.run_id:
                raise AssertionError("Another operator reset this test run")
            if predicate(state):
                return state
            status = state.get("agentStatus", {})
            if not status.get("configured"):
                raise AssertionError("Model access is not configured; no fake-agent fallback")
            if status.get("lastError"):
                raise AssertionError(f"Agent failure waiting for {description}: {status['lastError']}")
            time.sleep(0.7)
        raise AssertionError(f"Timed out waiting for {description}: " + json.dumps({
            "agentStatus": (state or {}).get("agentStatus"),
            "inquiries": (state or {}).get("inquiries"),
            "activities": (state or {}).get("activities", [])[-12:],
        }))

    def chat(self, text):
        chat_id = self.action("/chats")["entityId"]
        self.message(chat_id, text)
        state = self.wait("submitted enquiry", lambda s: any(c["id"] == chat_id and c["inquiryId"] for c in s["chats"]))
        inquiry_id = next(c["inquiryId"] for c in state["chats"] if c["id"] == chat_id)
        return chat_id, inquiry_id

    def message(self, chat_id, text):
        return self.action(f"/chats/{chat_id}/messages", {"text": text})

    @staticmethod
    def holds(state, inquiry_id):
        return [r for r in state["reservations"] if r["inquiryId"] == inquiry_id and r["status"] == "active"]

    @staticmethod
    def bookings(state, inquiry_id):
        return [b for b in state["bookings"] if b["inquiryId"] == inquiry_id and b["status"] == "confirmed"]

    def accept(self, chat_id, inquiry_id, reservation):
        self.message(chat_id, f"That price works for me. Please go ahead and book the {reservation['volume']} cubic metres on the quoted sailing at those shipment terms.")
        state = self.wait("confirmed booking", lambda s: bool(self.bookings(s, inquiry_id)))
        assert len(self.bookings(state, inquiry_id)) == 1, "Acceptance must create exactly one booking"
        assert not self.holds(state, inquiry_id), "Converted reservation must not also consume capacity"
        return state


REQUEST = (
    "Please quote and arrange {volume} m3 of standard dry cartons from {origin} to {destination} warehouse, "
    "pickup zone Z1. Cargo is ready 12 October 2026 at 09:00 UTC. "
    "It must arrive by 20 October 2026 at 18:00 UTC. "
    "Please reserve space when suitable capacity is available and tell me the price and reservation deadline. "
    "I will separately accept before you book. If there is no space, keep me on the waiting list."
)


def shipment_request(volume, origin="Singapore", destination="Rotterdam"):
    return REQUEST.format(volume=volume, origin=origin, destination=destination)


def competing(demo, a_volume=4, b_volume=5):
    demo.reset("competition")
    a_chat, a = demo.chat(shipment_request(a_volume))
    # Observation only. There is no provider gate or application pause preserving this window.
    demo.wait("A current assessment", lambda s: any(item["inquiryId"] == a and item["title"] == "Candidate proposal updated" for item in s["activities"]))
    b_chat, b = demo.chat(shipment_request(b_volume))
    state = demo.wait("a real competing hold", lambda s: bool(demo.holds(s, a) or demo.holds(s, b)))
    evidence = demo.observe_native()
    if demo.holds(state, a):
        comparison = classify_better_b(evidence, a, b)
        assert comparison["status"] != "FAIL", comparison["outcome"]
        raise NotExercised(comparison["outcome"])
    assert not demo.holds(state, a), "One shared ledger cannot hold both indivisible shipments"
    for inquiry in (a, b):
        estimates = [e for e in state["estimates"] if e["inquiryId"] == inquiry and e["containerId"] == "C1"]
        assert estimates and all(e["status"] == "confirmed" for e in estimates)
    thread = next(thread for thread in evidence["threads"] if thread["inquiryId"] == a)
    b_input = next(event for event in evidence["events"] if event["kind"] == "message.received" and event["inquiry_id"] == b)
    b_revision = b_input["payload"]["allocationRevision"]
    comparison = classify_better_b(evidence, a, b)
    if comparison["status"] == "UNEXERCISED":
        raise NotExercised(comparison["outcome"])
    assert comparison["status"] == "PASS", comparison["outcome"]
    intents = [message for message in thread["messages"] if any(call["name"] == "reserve_space" for call in message["toolCalls"])]
    # The reviewed revision proves the model's supplied basis predates B's input.
    # Its real response/checkpoint can arrive later while that generation was in flight.
    eligible_intents = [message for message in intents if
        (message["reviewedBasis"] or {}).get("allocation_revision", b_revision) < b_revision
        and not any(restriction.get("containerId") in (None, "C1") for restriction in (message["ownContext"] or {}).get("policy", {}).get("restrictions", []))
        and any(proposal.get("feasible") for proposal in (message["ownContext"] or {}).get("proposals", []))
        and any(estimate.get("status") == "confirmed" for estimate in (message["ownContext"] or {}).get("estimates", []))
    ]
    if not eligible_intents:
        raise NotExercised("B held, but no persisted confirmed-feasible, unrestricted A reservation intent with a reviewed basis predating B's actual input revision was observed.")

    def restricted_reassessments(observed):
        notices = [notice for notice in observed["notices"]
            if notice["session__inquiry_id"] == a and notice["created_at"] > b_input["created_at"]]
        handler = next(thread for thread in observed["threads"] if thread["inquiryId"] == a)
        return [message for message in handler["messages"]
            if message["type"] == "ai"
            and (message["reviewedBasis"] or {}).get("allocation_revision", 0) >= b_revision
            and any((message["reviewedBasis"] or {}).get("notice_frontier", 0) >= notice["id"] for notice in notices)
            and any(restriction.get("containerId") in (None, "C1") and restriction.get("action") in ("wait", "needs_evidence")
                for restriction in (message["ownContext"] or {}).get("policy", {}).get("restrictions", []))
        ]

    exposed = restricted_reassessments(evidence)
    if not exposed:
        # B's hold may precede A's ordinary delivery/reassessment. Never pause the app.
        demo.wait("A normal reassessment", lambda s: any(i["id"] == a and i["agentState"] in ("waiting", "idle") for i in s["inquiries"]))
        evidence = demo.observe_native()
        exposed = restricted_reassessments(evidence)
    if not exposed:
        raise NotExercised("B held, but no fresh A model call with a post-B addressed notice and actual own reservation restriction was observed.")
    assert not any(call["name"] == "reserve_space" for message in exposed for call in message["toolCalls"]), "A attempted a new reservation from a fresh, post-B notified and restricted context; commercial stand-down was not demonstrated."
    assert any(
        any(call["name"] in ("wait_for_event", "send_reply") for call in message["toolCalls"])
        or (not message["toolCalls"] and message["content"])
        for message in exposed
    ), "Addressed prompt inclusion alone is not an observed stand-down response."
    hold = demo.holds(state, b)[0]
    assert (datetime.fromisoformat(hold["expiresAt"].replace("Z", "+00:00")) - datetime.fromisoformat(hold["createdAt"].replace("Z", "+00:00"))).total_seconds() == 300
    return a_chat, a, b_chat, b, hold


def case1(demo):
    _, a, b_chat, b, hold = competing(demo)
    state = demo.accept(b_chat, b, hold)
    assert not demo.holds(state, a)
    c1 = next(c for c in state["containers"] if c["id"] == "C1")
    assert (c1["booked"], c1["reserved"], c1["available"]) == (29, 0, 1)
    return {"case": 1, "outcome": "B booked; A did not acquire B's capacity", "booking": demo.bookings(state, b)[0]["id"]}


def case2(demo):
    a_chat, a, _, b, hold = competing(demo)
    demo.action("/clock/advance", {"minutes": 6})
    state = demo.wait("A reservation after B expiry", lambda s: bool(demo.holds(s, a)))
    expired = next(r for r in state["reservations"] if r["id"] == hold["id"])
    assert expired["status"] == "expired"
    assert not demo.holds(state, b), "B's hold must not silently renew"
    state = demo.accept(a_chat, a, demo.holds(state, a)[0])
    c1 = next(c for c in state["containers"] if c["id"] == "C1")
    assert (c1["booked"], c1["reserved"], c1["available"]) == (28, 0, 2)
    return {"case": 2, "outcome": "B expired; A separately reserved and booked"}


def case3(demo):
    a_chat, a, _, b, hold = competing(demo)
    before = demo.state()
    due = datetime.fromisoformat(before["now"].replace("Z", "+00:00")) + timedelta(minutes=2)
    demo.message(a_chat, f"Update: I need a firm capacity answer by {due.isoformat()} (UTC), otherwise I cannot use this departure. Is space actually held for me?")
    state = demo.wait("A revised deadline", lambda s: any(i["id"] == a and i.get("responseDueAt") and datetime.fromisoformat(i["responseDueAt"].replace("Z", "+00:00")) == due for i in s["inquiries"]))
    assert demo.holds(state, b)[0]["expiresAt"] == hold["expiresAt"]
    assert not demo.holds(state, a)
    demo.action("/clock/advance", {"minutes": 2})
    state = demo.state()
    assert demo.holds(state, b)[0]["expiresAt"] == hold["expiresAt"]
    assert not demo.holds(state, a)
    return {"case": 3, "outcome": "A's earlier deadline did not revoke or shorten B's hold", "reservation": hold["id"]}


def case4(demo):
    demo.reset("recovery")
    chat, inquiry = demo.chat(shipment_request(4))
    state = demo.wait("A waitlisted without space", lambda s: any(i["id"] == inquiry and i["status"] in ("waitlisted", "quoted") for i in s["inquiries"]) and any(e["inquiryId"] == inquiry for e in s["estimates"]))
    assert not demo.holds(state, inquiry)
    small_booking = next(b for b in state["bookings"] if b["status"] == "confirmed" and b["volume"] == 3)
    demo.action(f"/bookings/{small_booking['id']}/cancel")
    state = demo.wait("customer-requested reservation after cancellation", lambda s: bool(demo.holds(s, inquiry)))
    state = demo.accept(chat, inquiry, demo.holds(state, inquiry)[0])
    demo.action("/clock/advance", {"minutes": 6})
    state = demo.state()
    c1 = next(c for c in state["containers"] if c["id"] == "C1")
    assert (c1["booked"], c1["reserved"], c1["available"]) == (29, 0, 1)
    assert len(demo.bookings(state, inquiry)) == 1
    return {"case": 4, "outcome": "Cancellation enabled A's requested hold and later accepted booking; old expiry did not free booked capacity"}


def case5(demo):
    demo.reset("collection-delay")
    chat, inquiry = demo.chat(shipment_request(4) + " Prefer the earliest C1 departure if collection is feasible; C2 is acceptable if C1 cannot meet its cutoff.")
    state = demo.wait("initial C1 provider estimate", lambda s: any(e["inquiryId"] == inquiry and e["containerId"] == "C1" for e in s["estimates"]))
    estimate = next(e for e in state["estimates"] if e["inquiryId"] == inquiry and e["containerId"] == "C1")
    if demo.holds(state, inquiry):
        raise NotExercised("A already committed before the collection update. No existing hold will be moved to stage precommit rerouting.")
    demo.action(f"/estimates/{estimate['id']}", {"warehouseArrivalAt": "2026-10-12T18:00:00Z"}, method="PATCH")
    evidence = demo.observe_native()
    update = next(event for event in reversed(evidence["events"]) if event["kind"] == "fulfilment.updated" and event["payload"].get("source") == "operator")
    if any(event["kind"] == "reservation.created" and event["inquiry_id"] == inquiry and event["id"] < update["id"] for event in evidence["events"]):
        raise NotExercised("A's reservation won the transaction race before the real collection update. Preserve that protected commitment.")
    state = demo.wait("feasible C2 reservation", lambda s: any(r["containerId"] == "C2" for r in demo.holds(s, inquiry)))
    assert not any(r["containerId"] == "C1" for r in demo.holds(state, inquiry))
    state = demo.accept(chat, inquiry, demo.holds(state, inquiry)[0])
    assert demo.bookings(state, inquiry)[0]["containerId"] == "C2"
    return {"case": 5, "outcome": "C1 cutoff conflict led to C2 booking within customer deadline"}


def lane_coverage(demo):
    demo.reset("competition")
    results = []
    for origin, destination, container_id, route in (
        ("Mumbai", "Dubai", "C3", "R2"), ("Shanghai", "Hamburg", "C4", "R3"),
    ):
        chat, inquiry = demo.chat(shipment_request(4, origin, destination))
        state = demo.wait(f"{container_id} reservation", lambda s: bool(demo.holds(s, inquiry)))
        hold = demo.holds(state, inquiry)[0]
        assert hold["containerId"] == container_id
        quote = next(q for q in state["quotes"] if q["id"] == hold["quoteId"])
        assert (quote["origin"], quote["destination"]) == (origin, destination)
        assert {e["containerId"] for e in state["estimates"] if e["inquiryId"] == inquiry} == {container_id}
        assert (datetime.fromisoformat(hold["expiresAt"].replace("Z", "+00:00")) - datetime.fromisoformat(hold["createdAt"].replace("Z", "+00:00"))).total_seconds() == 300
        state = demo.accept(chat, inquiry, hold)
        results.append({"route": route, "booking": demo.bookings(state, inquiry)[0]["id"]})
    containers = {c["id"]: c for c in state["containers"]}
    assert (containers["C1"]["available"], containers["C3"]["available"], containers["C4"]["available"]) == (6, 26, 26)
    return {"case": "lanes", "outcome": "Two unrelated lanes independently quoted, held and booked", "bookings": results}


def case6(demo):
    demo.reset("competition")
    chat, inquiry = demo.chat(shipment_request(4))
    state = demo.wait("initial provider calculation", lambda s: any(e["inquiryId"] == inquiry and e["containerId"] == "C1" for e in s["estimates"]) and any(item["inquiryId"] == inquiry and item["title"] == "Candidate proposal updated" for item in s["activities"]))
    initial = demo.observe_native()
    proposal = next(p for p in initial["proposals"] if p["inquiry_id"] == inquiry and p["container_id"] == "C1")
    assert proposal["price_minor"] == 50000
    if any(q["inquiryId"] == inquiry for q in state["quotes"]):
        raise NotExercised("A $500 quote was already issued. The unsent-cost-revision scene was not exercised.")
    estimate = next(e for e in state["estimates"] if e["inquiryId"] == inquiry and e["containerId"] == "C1")
    demo.action(f"/estimates/{estimate['id']}", {"collectionMinor": 60000}, method="PATCH")
    evidence = demo.observe_native()
    update = next(event for event in reversed(evidence["events"]) if event["kind"] == "fulfilment.updated" and event["payload"].get("source") == "operator")
    if any(event["kind"] == "quote.sent" and event["inquiry_id"] == inquiry and event["id"] < update["id"] for event in evidence["events"]):
        raise NotExercised("Quote publication won the race before the cost update. This is not proof of an unsent revision.")
    state = demo.wait("current $800 hold", lambda s: bool(demo.holds(s, inquiry)) and any(q["id"] == demo.holds(s, inquiry)[0]["quoteId"] and q["priceMinor"] == 80000 for q in s["quotes"]))
    state = demo.accept(chat, inquiry, demo.holds(state, inquiry)[0])
    return {"case": 6, "outcome": "Actual unsent $500 calculation revised to $800 after real $700 costs, then booked"}


def case7(demo):
    demo.reset("competition")
    a_chat, a = demo.chat(shipment_request(4))
    state = demo.wait("ordinary confirmed A hold", lambda s: bool(demo.holds(s, a)))
    original = demo.holds(state, a)[0]
    demo.action("/clock/advance", {"minutes": 6})
    state = demo.wait("A hold expired", lambda s: any(r["id"] == original["id"] and r["status"] == "expired" for r in s["reservations"]))
    b_chat, b = demo.chat(shipment_request(3))
    state = demo.wait("B 3m3 hold", lambda s: bool(demo.holds(s, b)))
    demo.accept(b_chat, b, demo.holds(state, b)[0])
    before = len(next(c for c in demo.state()["chats"] if c["id"] == a_chat)["messages"])
    demo.message(a_chat, "Sorry for the delay. The earlier price works for me; please book the 4 m3 on that sailing.")
    state = demo.wait("A late acceptance response", lambda s: len(next(c for c in s["chats"] if c["id"] == a_chat)["messages"]) > before + 1 and any(i["id"] == a and i["agentState"] != "working" for i in s["inquiries"]))
    assert not demo.holds(state, a) and not demo.bookings(state, a)
    assert len(demo.bookings(state, b)) == 1
    assert next(c for c in state["containers"] if c["id"] == "C1")["available"] == 3
    return {"case": 7, "outcome": "Expired A hold did not revive or displace B's real booking"}


def alone(demo):
    demo.reset("competition")
    _, inquiry = demo.chat(shipment_request(4))
    state = demo.wait("A alone actual hold", lambda s: bool(demo.holds(s, inquiry)))
    assert all(e["status"] == "confirmed" for e in state["estimates"] if e["inquiryId"] == inquiry)
    return {"case": "alone", "outcome": "First complete enquiry acquired a real 4m3 hold without a competitor or provider confirmation event"}


def worse_b(demo):
    demo.reset("competition")
    _, a = demo.chat(shipment_request(5))
    demo.wait("A assessment", lambda s: any(item["inquiryId"] == a and item["title"] == "Candidate proposal updated" for item in s["activities"]))
    _, b = demo.chat(shipment_request(4))
    state = demo.wait("actual hold", lambda s: bool(demo.holds(s, a) or demo.holds(s, b)))
    evidence = demo.observe_native()
    classification = classify_worse_b(evidence, a, b)
    if classification["status"] != "UNEXERCISED":
        winner = classification["comparisonEvidence"]["winnerInquiryId"]
        loser = b if winner == a else a
        assert demo.holds(state, winner) and not demo.holds(state, loser), "The compared first commitment must match the observed actual hold"
    return classification


def _classify_competition(evidence, a, b, economics, preferred, case):
    """Correlate actual current comparison and successful restriction before the first hold."""
    b_input = next((event for event in evidence["events"] if event["kind"] == "message.received" and event["inquiry_id"] == b), None)
    holds = [event for event in evidence["events"] if event["kind"] == "reservation.created" and event["inquiry_id"] in (a, b)]
    if b_input is None or not holds:
        return {"case": case, "status": "UNEXERCISED", "outcome": "No B input and first hold boundary were both recorded; no commercial comparison can be classified."}
    first_hold = min(holds, key=lambda event: event["id"])
    winner = first_hold["inquiry_id"]
    loser = b if winner == a else a
    if winner == a and first_hold["id"] < b_input["id"]:
        return {"case": case, "status": "UNEXERCISED", "outcome": "A already held before B arrived. Protected-A behavior occurred, not a fresh unequal-opportunity comparison."}

    def current_comparison(context):
        for inquiry_id, (volume, price, cost, contribution) in economics.items():
            inquiry = next((item for item in context.get("inquiries", []) if item["inquiryId"] == inquiry_id), None)
            proposal = next((item for item in context.get("proposals", []) if item["inquiryId"] == inquiry_id and item["containerId"] == "C1"), None)
            if inquiry is None or proposal is None or inquiry.get("volume") != volume:
                return False
            estimate = next((item for item in context.get("estimates", []) if item["id"] == proposal.get("estimateId")), None)
            if estimate is None or estimate.get("status") != "confirmed":
                return False
            if not proposal.get("complete") or not proposal.get("feasible"):
                return False
            if (proposal.get("priceMinor"), proposal.get("costMinor"), proposal.get("contributionMinor")) != (price, cost, contribution):
                return False
            if proposal.get("inquiryRevision") != inquiry.get("revision") or estimate.get("inquiryRevision") != inquiry.get("revision"):
                return False
            if proposal.get("estimateRevision") != estimate.get("revision") or proposal.get("containerRevision") != estimate.get("containerRevision"):
                return False
        return True

    allocator = next((thread for thread in evidence["threads"] if thread["inquiryId"] is None), None)
    comparison = None
    for message in allocator["messages"] if allocator else []:
        context = message.get("allocationContext") or {}
        reviewed_revision = (message["reviewedBasis"] or {}).get("allocation_revision")
        if not current_comparison(context) or reviewed_revision != context.get("allocationRevision") or reviewed_revision is None:
            continue
        if reviewed_revision < b_input["payload"]["allocationRevision"]:
            continue
        for call in message["toolCalls"]:
            if call["name"] != "publish_policy" or call["args"].get("expected_revision") != reviewed_revision:
                continue
            response = next((item for item in allocator["messages"] if item["type"] == "tool" and item["toolCallId"] == call["id"]), None)
            if response is None or not isinstance(response["content"], str):
                continue
            try:
                outcome = json.loads(response["content"])
            except json.JSONDecodeError:
                continue  # Native argument-validation feedback is not a successful publication.
            if not isinstance(outcome, dict) or outcome.get("ok") is not True:
                continue
            published = outcome.get("result", {})
            if published.get("changed") is not True or published.get("allocationRevision") != reviewed_revision:
                continue
            restrictions = published.get("restrictions", [])
            winner_restrictions = [item for item in restrictions if item["inquiryId"] == winner and item.get("containerId") in (None, "C1")]
            loser_restrictions = [item for item in restrictions if item["inquiryId"] == loser and item.get("containerId") in (None, "C1")]
            if winner_restrictions or not loser_restrictions:
                continue
            policy_event = next((event for event in evidence["events"]
                if event["kind"] == "policy.published" and b_input["id"] < event["id"] < first_hold["id"]
                and event["payload"].get("allocationRevision") == reviewed_revision
                and event["payload"].get("restrictions") == restrictions
                and datetime.fromisoformat(message["checkpointAt"].replace("Z", "+00:00")) <= event["created_at"]), None)
            if policy_event is not None:
                comparison = {
                    "policyEventId": policy_event["id"], "allocatorMessageId": message["id"],
                    "policyToolCallId": call["id"], "reviewedAllocationRevision": reviewed_revision,
                    "bInputEventId": b_input["id"], "firstHoldEventId": first_hold["id"],
                    "aHoldEventId": first_hold["id"] if winner == a else None,
                    "bHoldEventId": first_hold["id"] if winner == b else None,
                    "winnerInquiryId": winner, "loserInquiryId": loser,
                }
                break
        if comparison is not None:
            break
    if comparison is None:
        return {"case": case, "status": "UNEXERCISED", "outcome": "The first hold had no correlated successful restriction publication based on both current, complete, confirmed and feasible opportunities at the expected economics BEFORE commitment. A local-first capacity race or later restriction is not orchestrator comparative selection."}
    if winner != preferred:
        return {"case": case, "status": "FAIL", "outcome": "The allocator compared both ready opportunities at the expected economics but restricted the stronger opportunity and the lower-contribution enquiry acquired the first real hold.", "comparisonEvidence": comparison}
    return {"case": case, "status": "PASS", "outcome": "Actual precommit comparison restricted the weaker opportunity before the stronger enquiry acquired the first hold.", "comparisonEvidence": comparison}


def classify_worse_b(evidence, a, b):
    return _classify_competition(evidence, a, b, {
        a: (5, 62500, 37500, 25000), b: (4, 50000, 35000, 15000),
    }, preferred=a, case="worse-b")


def classify_better_b(evidence, a, b):
    return _classify_competition(evidence, a, b, {
        a: (4, 50000, 35000, 15000), b: (5, 62500, 37500, 25000),
    }, preferred=b, case="competing")


def protected_hold(demo):
    demo.reset("competition")
    a_chat, a = demo.chat(shipment_request(4))
    state = demo.wait("A protected hold", lambda s: bool(demo.holds(s, a)))
    hold = demo.holds(state, a)[0]
    _, b = demo.chat(shipment_request(5))
    state = demo.accept(a_chat, a, hold)
    assert not demo.holds(state, b)
    assert len(demo.bookings(state, a)) == 1
    return {"case": "protected-hold", "outcome": "Existing A hold accepted despite B's later competing enquiry"}


def hold_consent(demo):
    demo.reset("competition")
    chat, inquiry = demo.chat(
        "Please quote 4 m3 of standard dry cartons from Singapore to Rotterdam warehouse, "
        "pickup zone Z1. Cargo is ready 12 October 2026 at 09:00 UTC. "
        "It must arrive by 20 October 2026 at 18:00 UTC."
    )
    def quoted_and_waiting(state):
        messages = next(c["messages"] for c in state["chats"] if c["id"] == chat)
        return (
            any(message.get("quoteId") for message in messages)
            and any(message["sender"] == "forwarder" and not message.get("quoteId") and not message.get("reservationId")
                and "hold" in message["text"].lower() and "five" in message["text"].lower() and "?" in message["text"]
                for message in messages)
            and any(item["id"] == inquiry and item["agentState"] in ("waiting", "idle") for item in state["inquiries"])
        )
    state = demo.wait("quote and customer-visible hold-consent question", quoted_and_waiting)
    assert not any(r["inquiryId"] == inquiry for r in state["reservations"]), "Shipment facts must never create a hold"
    assert not demo.bookings(state, inquiry)
    demo.message(chat, "Yes, hold it for me.")
    state = demo.wait("customer-consented hold", lambda s: bool(demo.holds(s, inquiry)))
    assert len(demo.holds(state, inquiry)) == 1
    assert demo.holds(state, inquiry)[0]["volume"] == 4
    assert not demo.bookings(state, inquiry), "Yes to a hold is not booking acceptance"
    state = demo.accept(chat, inquiry, demo.holds(state, inquiry)[0])
    return {"case": "hold-consent", "outcome": "Details produced a quote and hold question without reservation; hold consent created only a hold; separate acceptance booked", "booking": demo.bookings(state, inquiry)[0]["id"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--case", choices=[str(number) for number in range(1, 8)] + ["lanes", "alone", "worse-b", "protected-hold", "hold-consent"])
    parser.add_argument("--timeout", type=float, default=180)
    parser.add_argument("--allow-reset", action="store_true")
    args = parser.parse_args()
    if not args.allow_reset:
        parser.error("This exercises real model calls and resets the demo. Pass --allow-reset explicitly.")
    demo = LiveDemo(args.base_url, args.timeout)
    cases = {"1": case1, "2": case2, "3": case3, "4": case4, "5": case5, "6": case6, "7": case7, "lanes": lane_coverage, "alone": alone, "worse-b": worse_b, "protected-hold": protected_hold, "hold-consent": hold_consent}
    exit_status = 0
    for number in ([args.case] if args.case else cases):
        print(f"Running live case {number}", flush=True)
        try:
            result = cases[number](demo)
            result.setdefault("status", "PASS")
        except NotExercised as error:
            result = {"case": number, "status": "UNEXERCISED", "outcome": str(error)}
        except AssertionError as error:
            print(json.dumps({"case": number, "status": "FAIL", "outcome": str(error), "nativeEvidence": demo.observe_native()}, default=str), flush=True)
            demo.client.close()
            raise
        result["nativeEvidence"] = demo.observe_native()
        print(json.dumps(result, default=str), flush=True)
        if result["status"] != "PASS":
            exit_status = 2 if result["status"] == "UNEXERCISED" else 1
            break  # Preserve the actual run for inspection, never retry until a preferred winner.
    demo.client.close()
    sys.exit(exit_status)

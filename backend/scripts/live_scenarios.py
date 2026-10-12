"""Exercise real HTTP + LangGraph workflows. Requires running API/worker and a model key.

This resets the selected demo world and makes billed model calls. It never supplies
agent answers or edits allocation policy. Use --allow-reset explicitly.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta
import json
import time
from uuid import uuid4

import httpx


class LiveDemo:
    def __init__(self, base_url: str, timeout: float):
        self.client = httpx.Client(base_url=base_url.rstrip("/"), timeout=30)
        self.timeout = timeout
        self.run_id = ""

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

    def chat(self, shipper, text):
        chat_id = self.action("/chats", {"shipper": shipper})["entityId"]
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
        self.message(chat_id, f"Accept {reservation['id']}. I accept the linked quote's price and shipment terms. Please confirm the booking.")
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


def competing(demo):
    demo.reset("competition")
    a_chat, a = demo.chat("Aster test", shipment_request(4))
    state = demo.wait("A collection evidence", lambda s: any(e["inquiryId"] == a and e["containerId"] == "C1" for e in s["estimates"]))
    estimate = next(e for e in state["estimates"] if e["inquiryId"] == a and e["containerId"] == "C1")
    assert not demo.holds(state, a), "A must not reserve while its collection evidence is provisional"
    b_chat, b = demo.chat("Beacon test", shipment_request(5))
    # Now both inquiries can be assessed. This is provider evidence, not an allocation command.
    demo.action(f"/estimates/{estimate['id']}", {"status": "confirmed"}, method="PATCH")
    state = demo.wait("B reservation", lambda s: bool(demo.holds(s, b)))
    assert not demo.holds(state, a), "A must not receive the same capacity"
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
    demo.action("/clock/advance", {"minutes": 5})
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
    chat, inquiry = demo.chat("Aster recovery", shipment_request(4))
    state = demo.wait("A waitlisted without space", lambda s: any(i["id"] == inquiry and i["status"] in ("waitlisted", "quoted") for i in s["inquiries"]) and any(e["inquiryId"] == inquiry for e in s["estimates"]))
    assert not demo.holds(state, inquiry)
    small_booking = next(b for b in state["bookings"] if b["status"] == "confirmed" and b["volume"] == 3)
    demo.action(f"/bookings/{small_booking['id']}/cancel")
    state = demo.wait("proactive reservation after cancellation", lambda s: bool(demo.holds(s, inquiry)))
    state = demo.accept(chat, inquiry, demo.holds(state, inquiry)[0])
    demo.action("/clock/advance", {"minutes": 6})
    state = demo.state()
    c1 = next(c for c in state["containers"] if c["id"] == "C1")
    assert (c1["booked"], c1["reserved"], c1["available"]) == (29, 0, 1)
    assert len(demo.bookings(state, inquiry)) == 1
    return {"case": 4, "outcome": "Cancellation proactively led to A booking; old expiry did not free booked capacity"}


def case5(demo):
    demo.reset("collection-delay")
    chat, inquiry = demo.chat("Aster alternate", shipment_request(4) + " Prefer the earliest C1 departure if collection is feasible; C2 is acceptable if C1 cannot meet its cutoff.")
    state = demo.wait("initial C1 provider estimate", lambda s: any(e["inquiryId"] == inquiry and e["containerId"] == "C1" for e in s["estimates"]))
    estimate = next(e for e in state["estimates"] if e["inquiryId"] == inquiry and e["containerId"] == "C1")
    assert not any(r["containerId"] == "C1" for r in demo.holds(state, inquiry))
    demo.action(f"/estimates/{estimate['id']}", {"status": "confirmed", "warehouseArrivalAt": "2026-10-12T18:00:00Z"}, method="PATCH")
    state = demo.wait("feasible C2 reservation", lambda s: any(r["containerId"] == "C2" for r in demo.holds(s, inquiry)))
    assert not any(r["containerId"] == "C1" for r in demo.holds(state, inquiry))
    state = demo.accept(chat, inquiry, demo.holds(state, inquiry)[0])
    assert demo.bookings(state, inquiry)[0]["containerId"] == "C2"
    return {"case": 5, "outcome": "C1 cutoff conflict led to C2 booking within customer deadline"}


def case6(demo):
    demo.reset("competition")
    results = []
    for origin, destination, container_id, route in (
        ("Mumbai", "Dubai", "C3", "R2"), ("Shanghai", "Hamburg", "C4", "R3"),
    ):
        chat, inquiry = demo.chat(f"{origin} lane test", shipment_request(4, origin, destination))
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
    return {"case": 6, "outcome": "Two unrelated lanes independently quoted, held and booked", "bookings": results}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--case", type=int, choices=range(1, 7))
    parser.add_argument("--timeout", type=float, default=180)
    parser.add_argument("--allow-reset", action="store_true")
    args = parser.parse_args()
    if not args.allow_reset:
        parser.error("This exercises real model calls and resets the demo. Pass --allow-reset explicitly.")
    demo = LiveDemo(args.base_url, args.timeout)
    cases = {1: case1, 2: case2, 3: case3, 4: case4, 5: case5, 6: case6}
    for number in ([args.case] if args.case else cases):
        print(f"Running live case {number}", flush=True)
        result = cases[number](demo)
        print(json.dumps(result), flush=True)
    demo.client.close()

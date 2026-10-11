"""Customer-visible requirement preservation and native invalid-argument recovery."""

import json

from django.test import TransactionTestCase
from langchain_core.messages import AIMessage
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode

from freight import services
from freight.models import Inquiry, Message, Reservation
from freight.tests import DomainHelpers, command_id
from orchestration.graphs import make_tools
from orchestration.runtime import session_for
from orchestration.test_support import execute_tool_with_connection_cleanup


class RequirementToolTests(DomainHelpers, TransactionTestCase):
    def graph(self, inquiry):
        builder = StateGraph(MessagesState)
        builder.add_node("tools", ToolNode(
            make_tools(session_for(self.world.run_id, inquiry.id)),
            wrap_tool_call=execute_tool_with_connection_cleanup,
        ))
        builder.add_edge(START, "tools")
        builder.add_edge("tools", END)
        return builder.compile()

    def call(self, graph, message_id, changes, call_id):
        return graph.invoke({"messages": [AIMessage(content="", tool_calls=[{
            "name": "update_requirements", "id": call_id, "type": "tool_call",
            "args": {
                "message_ids": [message_id], "changes": changes,
                "summary": "Customer supplied no additional shipment requirements." if not changes else "Customer updated shipment volume.",
                "interpretation": "requirements",
            },
        }])]})["messages"][-1]

    def test_invalid_arguments_are_returned_without_mutating_or_consuming_input(self):
        inquiry, message_id = self.customer(interpret=False)
        graph = self.graph(inquiry)
        failed = self.call(graph, message_id, {
            "volume": "", "route": "", "pickupZone": "",
            "cargoReadyAt": "2026-10-12T09:06:00Z",
            "latestDeliveryAt": "2026-10-12T09:06:00Z",
            "responseDueAt": "2026-10-12T09:06:00Z",
            "budgetMinor": 0, "waitlistOptIn": False, "status": "open",
        }, "bad-arguments")
        self.assertEqual(failed.status, "error")
        self.assertEqual(failed.tool_call_id, "bad-arguments")
        self.assertFalse(Message.objects.get(pk=message_id).processed)
        inquiry.refresh_from_db()
        self.assertIsNone(inquiry.volume)
        self.assertIsNone(inquiry.cargo_ready_at)
        self.assertIsNone(inquiry.budget_minor)

        corrected = self.call(graph, message_id, {}, "corrected-arguments")
        self.assertTrue(json.loads(corrected.content)["ok"])
        self.assertTrue(Message.objects.get(pk=message_id).processed)
        inquiry.refresh_from_db()
        self.assertIsNone(inquiry.volume)
        self.assertIsNone(inquiry.latest_delivery_at)
        self.assertFalse(Reservation.objects.filter(inquiry=inquiry).exists())

    def test_greeting_patch_preserves_an_existing_shipments_requirements(self):
        inquiry, _ = self.customer()
        before = Inquiry.objects.values("volume", "route", "pickup_zone", "cargo_ready_at", "latest_delivery_at", "response_due_at", "budget_minor", "waitlist_opt_in", "revision").get(pk=inquiry.id)
        message_id = services.receive_message(self.run, inquiry.chat_id, "Hi, thanks!", command_id())["entityId"]
        result = self.call(self.graph(inquiry), message_id, {}, "greeting")
        self.assertTrue(json.loads(result.content)["ok"])
        self.assertEqual(Inquiry.objects.values(*before).get(pk=inquiry.id), before)
        self.assertEqual(Message.objects.get(pk=message_id).interpretation, "acknowledgement")

    def test_partial_amendment_changes_only_the_supplied_requirement(self):
        inquiry, _ = self.customer()
        inquiry.refresh_from_db()
        original = inquiry.latest_delivery_at
        message_id = services.receive_message(self.run, inquiry.chat_id, "Actually it is 5 cubic metres.", command_id())["entityId"]
        result = self.call(self.graph(inquiry), message_id, {"volume": 5}, "volume-amendment")
        self.assertTrue(json.loads(result.content)["ok"])
        inquiry.refresh_from_db()
        self.assertEqual(inquiry.volume, 5)
        self.assertEqual(inquiry.latest_delivery_at, original)
        self.assertIsNone(inquiry.budget_minor)

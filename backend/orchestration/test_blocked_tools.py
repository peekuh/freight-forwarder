"""Real-domain failures through native tools/routing; no model response substitutes."""

import json
from uuid import uuid4

from django.test import TransactionTestCase
from langchain_core.messages import AIMessage
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode

from freight import services
from freight.models import Activity, Reservation
from freight.tests import DomainHelpers, command_id
from orchestration.graphs import FreightState, after_tools, load_agent_context, make_tools
from orchestration.runtime import session_for
from orchestration.test_support import database_node, execute_tool_with_connection_cleanup


class BlockedReservationToolTests(DomainHelpers, TransactionTestCase):
    def invoke_reservation(self, inquiry, quote):
        session = session_for(self.world.run_id, inquiry.id)

        def next_context(state):
            services.record_progress(
                run_id=session.run_id, inquiry_id=inquiry.id,
                title="Blocked tool continued", detail="Successor is observable if routing did not end.",
            )
            return {}

        builder = StateGraph(FreightState)
        builder.add_node("tools", ToolNode(
            make_tools(session), handle_tool_errors=False,
            wrap_tool_call=execute_tool_with_connection_cleanup,
        ))
        builder.add_node("context", database_node(next_context))
        builder.add_edge(START, "tools")
        builder.add_conditional_edges("tools", after_tools, {END: END, "context": "context"})
        builder.add_edge("context", END)
        call_id = str(uuid4())
        reviewed = load_agent_context(session, {})["context_basis"]
        result = builder.compile().invoke({"reviewed_basis": reviewed, "waiting_reason": "", "messages": [AIMessage(content="", tool_calls=[{
            "name": "reserve_space", "id": call_id, "type": "tool_call", "args": {"quote_id": quote["id"]},
        }])]})
        message = result["messages"][-1]
        self.assertEqual(message.tool_call_id, call_id)
        return result, json.loads(message.content)

    def assert_native_wait(self, inquiry, quote, code):
        result, outcome = self.invoke_reservation(inquiry, quote)
        self.assertFalse(outcome["ok"])
        self.assertEqual(outcome["code"], code)
        self.assertFalse(Activity.objects.filter(title="Blocked tool continued").exists())
        self.assertFalse(Reservation.objects.filter(inquiry=inquiry, status="active").exists())

    def test_allocation_review_ends_turn_with_matching_actual_error(self):
        inquiry, _ = self.customer()
        quote = self.offer(inquiry)
        self.assert_native_wait(inquiry, quote, "allocation_review")

    def test_policy_wait_ends_turn_without_another_model_retry(self):
        inquiry, _ = self.customer()
        quote = self.offer(inquiry)
        self.policy(waits=[inquiry.id])
        self.assert_native_wait(inquiry, quote, "allocation_restricted")

    def test_unconfirmed_provider_evidence_ends_turn_waiting_for_evidence(self):
        inquiry, _ = self.customer()
        quote = self.offer(inquiry, provisional=True)
        self.policy(allows=[inquiry.id])
        self.assert_native_wait(inquiry, quote, "unconfirmed_evidence")

    def test_stale_quote_can_continue_to_reinvestigation_not_business_wait(self):
        inquiry, _ = self.customer()
        quote = self.offer(inquiry)
        estimate = inquiry.estimates.get(container_id="C1")
        services.update_estimate(self.run, estimate.id, command_id(), {"otherMinor": estimate.other_minor + 50})
        services.record_proposal(self.run, inquiry.id, "C1")
        self.policy(allows=[inquiry.id])
        result, outcome = self.invoke_reservation(inquiry, quote)
        self.assertFalse(outcome["ok"])
        self.assertEqual(outcome["code"], "stale_quote")
        self.assertTrue(Activity.objects.filter(title="Blocked tool continued").exists())

"""Real-domain failures through native tools/routing; no model response substitutes."""

import json
from uuid import uuid4

from django.test import TransactionTestCase
from langchain_core.messages import AIMessage
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode

from freight import services
from freight.models import Activity, Event, Reservation
from freight.tests import DomainHelpers, command_id
from orchestration.graphs import FreightState, after_tools, load_agent_context, make_tools
from orchestration.runtime import session_for
from orchestration.test_support import database_node, execute_tool_with_connection_cleanup


class BlockedReservationToolTests(DomainHelpers, TransactionTestCase):
    def invoke_reservation(self, inquiry, quote, hold_message_id=None):
        if hold_message_id is None:
            hold_message_id = "" if inquiry.reservations.exists() else self.hold_source_id(inquiry.id) or ""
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
            "name": "reserve_space", "id": call_id, "type": "tool_call", "args": {"quote_id": quote["id"], "hold_message_id": hold_message_id},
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

    def test_absent_policy_does_not_end_native_turn_with_approval_wait(self):
        inquiry, _ = self.customer()
        quote = self.offer(inquiry)
        result, outcome = self.invoke_reservation(inquiry, quote)
        self.assertTrue(outcome["ok"])
        self.assertFalse(result["waiting_reason"])
        self.assertEqual(Reservation.objects.get(inquiry=inquiry).status, "active")

    def test_policy_wait_ends_turn_without_another_model_retry(self):
        inquiry, _ = self.customer()
        quote = self.offer(inquiry)
        self.policy(waits=[inquiry.id])
        self.assert_native_wait(inquiry, quote, "allocation_restricted")

    def test_unconfirmed_provider_evidence_ends_turn_waiting_for_evidence(self):
        inquiry, _ = self.customer()
        quote = self.offer(inquiry, provisional=True)
        
        self.assert_native_wait(inquiry, quote, "unconfirmed_evidence")

    def test_stale_quote_can_continue_to_reinvestigation_not_business_wait(self):
        inquiry, _ = self.customer()
        quote = self.offer(inquiry)
        estimate = inquiry.estimates.get(container_id="C1")
        services.update_estimate(self.run, estimate.id, command_id(), {"otherMinor": estimate.other_minor + 50})
        services.record_proposal(self.run, inquiry.id, "C1")
        
        result, outcome = self.invoke_reservation(inquiry, quote)
        self.assertFalse(outcome["ok"])
        self.assertEqual(outcome["code"], "stale_quote")
        self.assertTrue(Activity.objects.filter(title="Blocked tool continued").exists())

    def test_no_fresh_renewal_interest_ends_native_turn_without_silent_hold(self):
        inquiry, _ = self.customer()
        quote = self.offer(inquiry)
        self.hold(inquiry, quote)
        services.advance_clock(self.run, command_id(), 5)
        self.assert_native_wait(inquiry, quote, "fresh_interest_required")

    def test_missing_renewal_argument_is_runnable_when_actual_fresh_request_is_classified(self):
        inquiry, _ = self.customer()
        quote = self.offer(inquiry)
        old = self.hold(inquiry, quote)
        services.advance_clock(self.run, command_id(), 5)
        receipt = services.receive_message(self.run, inquiry.chat_id, "Please hold again now.", command_id())["entityId"]
        services.update_requirements(self.run, inquiry.id, [receipt], {}, "New post-expiry hold request.", interpretation="renewal_request")
        services.prepare_options(self.run, inquiry.id)
        result, outcome = self.invoke_reservation(inquiry, quote)
        self.assertEqual(outcome["code"], "fresh_interest_required")
        self.assertFalse(result["waiting_reason"])
        self.assertTrue(Activity.objects.filter(title="Blocked tool continued").exists())
        self.assertFalse(Reservation.objects.filter(inquiry=inquiry, status="active").exists())
        corrected, outcome = self.invoke_reservation(inquiry, quote, hold_message_id=receipt)
        self.assertTrue(outcome["ok"])
        self.assertFalse(corrected["waiting_reason"])
        self.assertNotEqual(outcome["result"]["id"], old["id"])
        self.assertEqual(Reservation.objects.get(pk=old["id"]).status, "expired")
        self.assertFalse(Event.objects.filter(run_id=self.run, kind="policy.published").exists())

    def test_fresh_quote_acceptance_with_missing_renewal_id_remains_runnable(self):
        inquiry, _ = self.customer()
        quote = self.offer(inquiry)
        old = self.hold(inquiry, quote)
        services.advance_clock(self.run, command_id(), 5)
        acceptance = services.receive_message(self.run, inquiry.chat_id, f"Please book quote {quote['id']}; I accept those terms.", command_id())["entityId"]
        services.update_requirements(self.run, inquiry.id, [acceptance], {}, "Fresh post-expiry quote acceptance.", interpretation="quote_acceptance")
        services.prepare_options(self.run, inquiry.id)
        result, outcome = self.invoke_reservation(inquiry, quote)
        self.assertEqual(outcome["code"], "fresh_interest_required")
        self.assertFalse(result["waiting_reason"])
        corrected, outcome = self.invoke_reservation(inquiry, quote, hold_message_id=acceptance)
        self.assertTrue(outcome["ok"])
        self.assertFalse(corrected["waiting_reason"])
        renewed = outcome["result"]
        booking = services.confirm_booking(self.run, inquiry.id, renewed["id"], acceptance, command_id())
        self.assertEqual(booking["status"], "confirmed")
        self.assertNotEqual(renewed["id"], old["id"])
        self.assertEqual(Reservation.objects.get(pk=old["id"]).status, "expired")
        self.assertFalse(Event.objects.filter(run_id=self.run, kind="policy.published").exists())

    def test_supplied_fresh_acknowledgement_id_can_receive_intent_correction_before_retry(self):
        inquiry, _ = self.customer()
        quote = self.offer(inquiry)
        old = self.hold(inquiry, quote)
        services.advance_clock(self.run, command_id(), 5)
        receipt = services.receive_message(self.run, inquiry.chat_id, "Please hold again now.", command_id())["entityId"]
        services.update_requirements(self.run, inquiry.id, [receipt], {}, "Acknowledged without classifying renewal intent.")
        result, outcome = self.invoke_reservation(inquiry, quote, hold_message_id=receipt)
        self.assertEqual(outcome["code"], "fresh_interest_required")
        self.assertFalse(result["waiting_reason"])
        self.assertTrue(Activity.objects.filter(title="Blocked tool continued").exists())
        self.assertFalse(Reservation.objects.filter(inquiry=inquiry, status="active").exists())
        services.update_requirements(self.run, inquiry.id, [receipt], {}, "Actual post-expiry request to hold again.", interpretation="renewal_request")
        services.prepare_options(self.run, inquiry.id)
        corrected, outcome = self.invoke_reservation(inquiry, quote, hold_message_id=receipt)
        self.assertTrue(outcome["ok"])
        self.assertFalse(corrected["waiting_reason"])
        self.assertNotEqual(outcome["result"]["id"], old["id"])
        self.assertEqual(Reservation.objects.get(pk=old["id"]).status, "expired")
        self.assertFalse(Event.objects.filter(run_id=self.run, kind="policy.published").exists())

    def test_initial_missed_hold_request_remains_runnable_for_classification(self):
        inquiry, _ = self.customer(request_hold=False)
        quote = self.offer(inquiry)
        receipt = services.receive_message(self.run, inquiry.chat_id, "Yes, hold it for me.", command_id())["entityId"]
        services.update_requirements(self.run, inquiry.id, [receipt], {}, "Acknowledged without hold classification.")
        result, outcome = self.invoke_reservation(inquiry, quote, hold_message_id=receipt)
        self.assertEqual(outcome["code"], "hold_consent_required")
        self.assertFalse(result["waiting_reason"])
        self.assertFalse(Reservation.objects.filter(inquiry=inquiry).exists())
        services.update_requirements(self.run, inquiry.id, [receipt], {}, "Actual answer to the hold question.", interpretation="hold_request")
        services.prepare_options(self.run, inquiry.id)
        result, outcome = self.invoke_reservation(inquiry, quote, hold_message_id=receipt)
        self.assertTrue(outcome["ok"])
        self.assertFalse(result["waiting_reason"])

    def test_details_only_failure_remains_runnable_to_ask_consent(self):
        inquiry, source = self.customer(request_hold=False)
        quote = self.offer(inquiry)
        result, outcome = self.invoke_reservation(inquiry, quote, hold_message_id=source)
        self.assertEqual(outcome["code"], "hold_consent_required")
        self.assertFalse(result["waiting_reason"])
        self.assertFalse(Reservation.objects.filter(inquiry=inquiry).exists())

"""Real domain + native tool boundaries, not simulated model decisions."""
import json

from django.test import TransactionTestCase
from langchain_core.messages import AIMessage
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode

from freight import services
from freight.models import Booking, Proposal, Quote, Reservation
from freight.tests import DomainHelpers, command_id
from orchestration.graphs import FreightState, make_tools
from orchestration.models import WorkItem
from orchestration.runtime import model_delivery, notify_inquiry, session_for
from orchestration.test_support import execute_tool_with_connection_cleanup


class OperationalNoticeTests(DomainHelpers, TransactionTestCase):
    def invoke_tool(self, session, name, args, call_id):
        builder = StateGraph(FreightState)
        builder.add_node("tools", ToolNode(
            make_tools(session), wrap_tool_call=execute_tool_with_connection_cleanup,
        ))
        builder.add_edge(START, "tools")
        builder.add_edge("tools", END)
        result = builder.compile().invoke({"messages": [AIMessage(content="", tool_calls=[{
            "name": name, "id": call_id, "type": "tool_call", "args": args,
        }])]})
        return json.loads(result["messages"][-1].content)

    def test_confirmation_task_reaches_handler_without_private_rationale_and_can_refresh_while_waiting(self):
        inquiry, _ = self.customer()
        old_quote = self.offer(inquiry, provisional=True)
        estimate = inquiry.estimates.get(container_id="C1")
        old_revision = estimate.revision
        services.update_estimate(self.run, estimate.id, command_id(), {"status": "confirmed"})
        estimate.refresh_from_db()
        self.assertEqual(estimate.revision, old_revision + 1)
        self.assertEqual(Proposal.objects.get(inquiry=inquiry, container_id="C1").estimate_revision, old_revision)
        private_reason = "PRIVATE_COMPETITOR_RATIONALE: another customer has a different commercial margin."
        instruction = (
            f"Collection estimate {estimate.id} changed to revision {estimate.revision}. "
            f"Your proposal uses revision {old_revision}. Re-fetch evidence using prepare_options "
            "and refresh the assessment BEFORE waiting for allocation. Investigation needs no reservation permission."
        )
        outcome = self.invoke_tool(session_for(self.world.run_id), "publish_policy", {
            "expected_revision": services.get_world().allocation_revision,
            "restrictions": [{"inquiryId": inquiry.id, "containerId": "C1", "action": "wait", "reason": private_reason}],
            "summary": private_reason,
            "notifications": [{"inquiry_id": inquiry.id, "instruction": instruction}],
        }, "confirmation-policy")
        self.assertTrue(outcome["ok"])
        work = WorkItem.objects.get(session__inquiry_id=inquiry.id)
        delivery = model_delivery(work)
        self.assertIn(estimate.id, delivery["instruction"])
        self.assertIn("prepare_options", delivery["instruction"])
        self.assertNotIn(private_reason, json.dumps(delivery))
        self.assertIn(private_reason, json.dumps(services.get_agent_context(self.run)["policy"]))
        self.assertEqual(services.get_agent_context(self.run, inquiry.id)["policy"]["restrictions"][0]["action"], "wait")

        # Refresh remains a handler operation and must run even while its hold is forbidden.
        refreshed = self.invoke_tool(work.session, "prepare_options", {}, "refresh-confirmed-evidence")
        self.assertTrue(refreshed["ok"])
        proposal = Proposal.objects.get(inquiry=inquiry, container_id="C1")
        self.assertEqual(proposal.estimate_revision, estimate.revision)
        self.assertFalse(services.get_agent_context(self.run)["outstandingAssessments"])
        self.assertEqual(services.get_world().policy["restrictions"][0]["action"], "wait")
        self.assertFalse(Reservation.objects.filter(inquiry=inquiry).exists())
        self.assertFalse(Booking.objects.filter(inquiry=inquiry).exists())
        self.assertEqual(Quote.objects.get(pk=old_quote["id"]).estimate_revision, old_revision)

    def test_refresh_notice_cannot_grant_reservation_or_reveal_private_policy(self):
        inquiry, _ = self.customer()
        quote = self.offer(inquiry)
        self.policy(waits=[inquiry.id])
        notice = notify_inquiry(self.world.run_id, inquiry.id,
            "Re-fetch your collection estimate and update shipment options. This is not capacity authorization.",
            "refresh-does-not-authorize")
        work = WorkItem.objects.get(pk=notice["workId"])
        self.assertEqual(model_delivery(work)["inquiryId"], inquiry.id)
        self.assert_domain_error("allocation_restricted", services.reserve_space,
            self.run, inquiry.id, quote["id"], command_id(), hold_message_id=self.hold_source_id(inquiry.id))
        self.assertFalse(Reservation.objects.filter(inquiry=inquiry).exists())

    def test_raw_private_event_data_is_not_delivered_as_operational_instruction(self):
        inquiry, _ = self.customer()
        session = session_for(self.world.run_id, inquiry.id)
        work = WorkItem.objects.create(session=session, deduplication_key="private-event-boundary", payload={
            "kind": "message.received", "instruction": "PRIVATE_EVENT_DATA", "reason": "PRIVATE_COMMERCIAL_RATIONALE",
        })
        delivered = json.dumps(model_delivery(work))
        self.assertNotIn("PRIVATE_EVENT_DATA", delivered)
        self.assertNotIn("PRIVATE_COMMERCIAL_RATIONALE", delivered)

    def test_invalid_policy_arguments_do_not_publish_and_corrected_native_call_can_proceed(self):
        inquiry, _ = self.customer()
        session = session_for(self.world.run_id)
        policy_before = services.get_world().policy
        builder = StateGraph(FreightState)
        builder.add_node("tools", ToolNode(
            make_tools(session), wrap_tool_call=execute_tool_with_connection_cleanup,
        ))
        builder.add_edge(START, "tools")
        builder.add_edge("tools", END)
        args = {
            "expected_revision": services.get_world().allocation_revision,
            "restrictions": [{"inquiryId": inquiry.id, "action": "wait", "reason": "Await provider evidence.", "conditions": ["Provider confirms."]}],
            "summary": "Evidence pending.",
            "notifications": [{"inquiry_id": inquiry.id, "instruction": "Re-fetch your provider evidence before waiting."}],
        }
        result = builder.compile().invoke({"messages": [AIMessage(content="", tool_calls=[{
            "name": "publish_policy", "id": "invalid-policy", "type": "tool_call", "args": args,
        }])]})
        self.assertEqual(result["messages"][-1].status, "error")
        self.assertEqual(services.get_world().policy, policy_before)
        self.assertFalse(WorkItem.objects.exists())

        del args["restrictions"][0]["conditions"]
        args["restrictions"][0]["reason"] = "Await provider confirmation."
        corrected = self.invoke_tool(session, "publish_policy", args, "corrected-policy")
        self.assertTrue(corrected["ok"])
        self.assertEqual(services.get_world().policy["restrictions"][0]["action"], "wait")
        self.assertEqual(WorkItem.objects.get().session.inquiry_id, inquiry.id)

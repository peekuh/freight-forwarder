from datetime import timedelta
from uuid import uuid4

from django.test import TransactionTestCase, override_settings
from django.utils import timezone
from langchain_core.messages import AIMessage
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode

from core.errors import DomainError
from freight.models import Chat, Event, Inquiry, World
from orchestration.graphs import make_tools
from orchestration.models import AgentSession, WorkItem
from orchestration.runtime import (
    claim_work, dispatch_events, finish_work, heartbeat, notify_inquiry, recover_work,
    runtime_status, session_for,
)
from orchestration.test_support import execute_tool_with_connection_cleanup


class DurableRuntimeTests(TransactionTestCase):
    """Tests deterministic delivery metadata, never substitutes fake model decisions."""

    def setUp(self):
        self.world = World.objects.create(now=timezone.now(), scenario_id="competition")
        self.chat = Chat.objects.create(run_id=self.world.run_id, shipper="Test shipper")
        self.inquiry = Inquiry.objects.create(run_id=self.world.run_id, chat=self.chat)

    def event(self, kind, inquiry_id=None):
        return Event.objects.create(run_id=self.world.run_id, kind=kind, inquiry_id=inquiry_id, payload={"changed": True})

    def test_customer_delivery_is_direct_and_orchestrator_delivery_is_durable(self):
        event = self.event("message.received", self.inquiry.id)
        dispatch_events()
        dispatch_events()
        self.assertEqual(WorkItem.objects.filter(event_id=event.id).count(), 2)
        self.assertEqual(set(WorkItem.objects.filter(event_id=event.id).values_list("session__kind", flat=True)), {"inquiry", "orchestrator"})
        event.refresh_from_db()
        self.assertIsNotNone(event.dispatched_at)

    def test_external_evidence_does_not_deterministically_choose_recipients(self):
        for kind in ("fulfilment.updated", "world.routes_updated"):
            with self.subTest(kind=kind):
                event = self.event(kind, self.inquiry.id)
                dispatch_events()
                item = WorkItem.objects.get(event_id=event.id)
                self.assertEqual(item.session.kind, "orchestrator")
                self.assertFalse(AgentSession.objects.filter(kind="inquiry").exists())

    def test_progress_reply_quote_and_policy_do_not_trigger_agent_loops(self):
        for kind in ["progress.recorded", "message.sent", "quote.sent", "policy.published", "chat.created"]:
            self.event(kind, self.inquiry.id)
        dispatch_events()
        self.assertFalse(WorkItem.objects.exists())
        self.assertFalse(Event.objects.filter(dispatched_at__isnull=True).exists())

    def test_claim_serializes_one_session_but_allows_other_sessions(self):
        handler = session_for(self.world.run_id, self.inquiry.id)
        allocator = session_for(self.world.run_id)
        first = WorkItem.objects.create(session=handler, deduplication_key="one")
        WorkItem.objects.create(session=handler, deduplication_key="two")
        third = WorkItem.objects.create(session=allocator, deduplication_key="three")
        self.assertEqual(claim_work(self.world.run_id).id, first.id)
        self.assertEqual(claim_work(self.world.run_id).id, third.id)
        self.assertIsNone(claim_work(self.world.run_id))
        finish_work(first, waiting_reason="Customer clarification")
        self.assertEqual(claim_work(self.world.run_id).deduplication_key, "two")

    def test_restart_recovers_interrupted_work_without_automatically_retrying_errors(self):
        session = session_for(self.world.run_id, self.inquiry.id)
        session.status = "working"
        session.save()
        interrupted = WorkItem.objects.create(session=session, deduplication_key="interrupted", status="running")
        failed = WorkItem.objects.create(session=session, deduplication_key="failed", status="error")
        self.assertEqual(recover_work(self.world.run_id), 1)
        interrupted.refresh_from_db()
        failed.refresh_from_db()
        self.assertEqual(interrupted.status, "queued")
        self.assertEqual(failed.status, "error")
        self.assertEqual(recover_work(self.world.run_id, retry_errors=True), 1)

    def test_reset_cancels_old_work_and_prevents_old_error_from_mutating_new_world(self):
        session = session_for(self.world.run_id, self.inquiry.id)
        item = WorkItem.objects.create(session=session, deduplication_key="old", status="running")
        item.session = session
        old_run = self.world.run_id
        self.world.run_id = uuid4()
        self.world.save()
        dispatch_events()
        finish_work(item, error="Late old-run model failure")
        session.refresh_from_db()
        item.refresh_from_db()
        self.assertEqual(session.status, "cancelled")
        self.assertEqual(session.last_error, "")
        self.assertEqual(item.status, "cancelled")
        self.assertIsNone(runtime_status()["lastError"])
        with self.assertRaises(DomainError):
            notify_inquiry(old_run, self.inquiry.id, "Late notice", "stale")

    def test_addressed_notice_is_idempotent_and_does_not_publish_policy(self):
        first = notify_inquiry(self.world.run_id, self.inquiry.id, "Review fresh policy", "notice")
        second = notify_inquiry(self.world.run_id, self.inquiry.id, "Review fresh policy", "notice")
        self.assertEqual(first["workId"], second["workId"])
        self.assertTrue(first["queued"])
        self.assertFalse(second["queued"])
        self.world.refresh_from_db()
        self.assertEqual(self.world.policy, {})

    @override_settings(OPENAI_API_KEY="test-placeholder", LLM_MODEL="gpt-4.1-mini")
    def test_runtime_status_reports_heartbeat_expiry_and_current_run_errors(self):
        heartbeat(self.world.run_id)
        self.assertTrue(runtime_status()["configured"])
        self.assertTrue(runtime_status()["workerOnline"])
        allocator = session_for(self.world.run_id)
        allocator.heartbeat_at = timezone.now() - timedelta(seconds=31)
        allocator.last_error = "Model provider unavailable"
        allocator.save()
        status = runtime_status()
        self.assertFalse(status["workerOnline"])
        self.assertEqual(status["lastError"], "Model provider unavailable")
        self.assertIn(str(self.world.run_id), allocator.thread_id)
        self.assertNotEqual(allocator.thread_id, session_for(self.world.run_id, self.inquiry.id).thread_id)

    def publish_using_native_tool(self, recipients, call_id="test-policy-call"):
        session = session_for(self.world.run_id)
        builder = StateGraph(MessagesState)
        builder.add_node("tools", ToolNode(
            make_tools(session), handle_tool_errors=False,
            wrap_tool_call=execute_tool_with_connection_cleanup,
        ))
        builder.add_edge(START, "tools")
        builder.add_edge("tools", END)
        return builder.compile().invoke({"messages": [AIMessage(content="", tool_calls=[{
            "name": "publish_policy", "id": call_id, "type": "tool_call",
            "args": {
                "expected_revision": self.world.allocation_revision,
                "decisions": [{"inquiryId": self.inquiry.id, "containerId": None, "action": "wait", "reason": "Investigate current provider evidence"}],
                "summary": "Handler must investigate before reserving.",
                "notifications": [{"inquiry_id": recipient, "instruction": "Re-fetch your provider evidence and refresh the assessment before waiting for allocation."} for recipient in recipients],
            },
        }])]})

    def test_native_policy_tool_commits_selected_notices_and_deduplicates_replay(self):
        self.world.review_required = True
        self.world.save()
        self.publish_using_native_tool([self.inquiry.id])
        self.publish_using_native_tool([self.inquiry.id])
        self.world.refresh_from_db()
        self.assertFalse(self.world.review_required)
        self.assertEqual(self.world.policy["decisions"][0]["action"], "wait")
        notice = WorkItem.objects.get(session__kind="inquiry")
        self.assertEqual(notice.session.inquiry_id, self.inquiry.id)
        self.assertEqual(notice.payload["kind"], "orchestrator.notice")

    def test_invalid_selected_recipient_rolls_back_policy_and_every_notice(self):
        import json

        self.world.review_required = True
        self.world.save()
        result = self.publish_using_native_tool([self.inquiry.id, "missing-inquiry"])
        outcome = json.loads(result["messages"][-1].content)
        self.assertFalse(outcome["ok"])
        self.assertEqual(outcome["code"], "inquiry_not_found")
        self.world.refresh_from_db()
        self.assertTrue(self.world.review_required)
        self.assertEqual(self.world.policy, {})
        self.assertFalse(WorkItem.objects.exists())
        self.assertFalse(Event.objects.filter(kind="policy.published").exists())

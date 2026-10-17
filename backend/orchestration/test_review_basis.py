"""Real PostgreSQL, ToolNode and checkpoint tests of delivered-context commitment guards.

The fixture graphs execute explicit tools, not simulated commercial model decisions.
"""
import json
from concurrent.futures import ThreadPoolExecutor
from threading import Event as ThreadEvent
from unittest.mock import patch
from uuid import uuid4

from django.db import close_old_connections, connections
from django.test import TransactionTestCase
from langchain_core.messages import AIMessage, HumanMessage
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode

from core.errors import DomainError
from freight import services
from freight.models import Event, Reservation
from freight.seed import seed_demo
from freight.tests import DomainHelpers, command_id
from orchestration.graphs import FreightState, after_tools, load_agent_context, make_tools
from orchestration.models import WorkItem
from orchestration.runtime import notify_inquiry, session_for
from orchestration.test_support import database_node, execute_tool_with_connection_cleanup
from orchestration.worker import postgres_connection_string


class ReviewedNoticeBoundaryTests(DomainHelpers, TransactionTestCase):
    def setUp(self):
        super().setUp()
        self.inquiry, self.hold_message_id = self.customer()
        self.quote = self.offer(self.inquiry)
        
        self.session = session_for(self.world.run_id, self.inquiry.id)

    def context(self, state=None):
        return load_agent_context(self.session, state or {})

    def graph(self, saver=None):
        builder = StateGraph(FreightState)
        builder.add_node("tools", ToolNode(make_tools(self.session), handle_tool_errors=False,
            wrap_tool_call=execute_tool_with_connection_cleanup))
        builder.add_node("context", database_node(lambda state: load_agent_context(self.session, state)))
        builder.add_edge(START, "tools")
        builder.add_conditional_edges("tools", after_tools, {END: END, "context": "context"})
        builder.add_edge("context", END)
        return builder.compile(checkpointer=saver)

    def intent(self, basis, call_id=None, quote_id=None):
        return {"waiting_reason": "", "reviewed_basis": basis, "messages": [AIMessage(content="", tool_calls=[{
            "name": "reserve_space", "id": call_id or str(uuid4()), "type": "tool_call",
            "args": {"quote_id": quote_id or self.quote["id"], "hold_message_id": self.hold_message_id},
        }])]}

    def outcome(self, result):
        message = next(message for message in reversed(result["messages"]) if message.type == "tool")
        return json.loads(message.content), message

    def notice(self, instruction="Re-read your current own policy before considering a new hold."):
        return notify_inquiry(self.world.run_id, self.inquiry.id, instruction, str(uuid4()))

    def test_confirmed_first_customer_without_competitor_can_get_real_native_hold(self):
        basis = self.context()["context_basis"]
        result = self.graph().invoke(self.intent(basis))
        outcome, _ = self.outcome(result)
        self.assertTrue(outcome["ok"])
        self.assertEqual(Reservation.objects.get(inquiry=self.inquiry).status, "active")
        self.assertEqual(self.inquiry.estimates.get(container_id="C1").status, "confirmed")

    def test_missing_basis_requires_context_but_does_not_forge_model_reassessment(self):
        result = self.graph().invoke(self.intent({}))
        outcome, _ = self.outcome(result)
        self.assertEqual(outcome["code"], "review_context_changed")
        self.assertFalse(result["waiting_reason"])
        self.assertEqual(result["reviewed_basis"], {})
        self.assertEqual(result["context_basis"], self.context()["context_basis"])
        self.assertFalse(Reservation.objects.filter(inquiry=self.inquiry).exists())

    def test_notice_during_generation_without_world_revision_change_is_included_before_retry(self):
        supplied = self.context()
        revision = services.get_world().revision
        notice = self.notice("Refresh your own proposal with prepare_options before deciding whether to wait.")
        self.assertEqual(services.get_world().revision, revision)
        result = self.graph().invoke(self.intent(supplied["context_basis"], "stale-intent"))
        outcome, message = self.outcome(result)
        self.assertEqual(message.tool_call_id, "stale-intent")
        self.assertEqual(outcome["code"], "review_context_changed")
        self.assertFalse(result["waiting_reason"])
        self.assertEqual(result["reviewed_basis"], supplied["context_basis"])
        self.assertEqual(result["context_basis"]["notice_frontier"], int(notice["workId"]))
        exposed = next(message for message in result["messages"] if message.id == f"work-{notice['workId']}")
        self.assertIsInstance(exposed, HumanMessage)
        self.assertIn("prepare_options", exposed.content)
        self.assertEqual(WorkItem.objects.get(pk=notice["workId"]).status, "queued")
        self.assertFalse(Reservation.objects.filter(inquiry=self.inquiry).exists())

    def test_arrived_actual_restriction_reroutes_old_intent_then_blocks_fresh_attempt(self):
        supplied = self.context()["context_basis"]
        self.policy(waits=[self.inquiry.id])
        notice = self.notice("This departure now has an operational restriction. Reassess your own current facts.")
        stale = self.graph().invoke(self.intent(supplied, "before-restriction"))
        self.assertEqual(self.outcome(stale)[0]["code"], "review_context_changed")
        self.assertFalse(stale["waiting_reason"])
        self.assertEqual(stale["context_basis"]["notice_frontier"], int(notice["workId"]))
        fresh = self.graph().invoke(self.intent(stale["context_basis"], "after-restriction"))
        self.assertEqual(self.outcome(fresh)[0]["code"], "allocation_restricted")
        self.assertTrue(fresh["waiting_reason"])
        self.assertFalse(Reservation.objects.filter(inquiry=self.inquiry).exists())

    def test_context_preparation_does_not_acknowledge_notice_even_if_world_revision_is_current(self):
        supplied = self.context()
        self.notice()
        prepared = self.context(supplied)
        self.assertNotIn("reviewed_basis", prepared)
        intent = self.intent(supplied["context_basis"])
        result = self.graph().invoke({**prepared, **intent, "messages": [*prepared["messages"], *intent["messages"]]})
        self.assertEqual(self.outcome(result)[0]["code"], "review_context_changed")
        self.assertFalse(Reservation.objects.filter(inquiry=self.inquiry).exists())

    def test_done_and_running_notices_remain_in_frontier_and_other_recipients_do_not(self):
        for status in ("done", "running"):
            notice = self.notice()
            WorkItem.objects.filter(pk=notice["workId"]).update(status=status)
        current = self.context()
        self.assertEqual(len(current["messages"]), 2)
        other, _ = self.customer("Other", volume=1, origin="Mumbai", destination="Dubai")
        services.prepare_options(self.run, other.id)
        
        basis = self.context()["context_basis"]
        notify_inquiry(self.world.run_id, other.id, "PRIVATE_OTHER_INSTRUCTION", str(uuid4()))
        self.assertEqual(self.context()["context_basis"], basis)
        self.assertNotIn("PRIVATE_OTHER_INSTRUCTION", json.dumps([message.content for message in self.context()["messages"]]))
        outcome, _ = self.outcome(self.graph().invoke(self.intent(basis)))
        self.assertTrue(outcome["ok"])

    def test_committed_reservation_receipt_replay_precedes_new_notice_and_revision_checks(self):
        basis = self.context()["context_basis"]
        intent = self.intent(basis, "receipt-window")
        first, _ = self.outcome(self.graph().invoke(intent))
        self.notice()
        replay, _ = self.outcome(self.graph().invoke(self.intent({}, "receipt-window")))
        self.assertEqual(first, replay)
        self.assertEqual(Reservation.objects.filter(inquiry=self.inquiry).count(), 1)
        conflict, _ = self.outcome(self.graph().invoke(self.intent({}, "receipt-window", "different-quote")))
        self.assertEqual(conflict["code"], "command_conflict")

    def test_reset_rejects_old_basis_and_tool_run(self):
        basis = self.context()["context_basis"]
        self.notice()
        seed_demo("competition")
        with self.assertRaises(DomainError) as caught:
            self.graph().invoke(self.intent(basis))
        self.assertEqual(caught.exception.code, "stale_run")
        with self.assertRaises(DomainError):
            self.context()
        self.assertFalse(Reservation.objects.filter(status="active").exists())

    def test_notice_cannot_commit_between_guard_and_domain_reservation_on_another_connection(self):
        supplied = self.context()["context_basis"]
        entered = ThreadEvent()
        attempting = ThreadEvent()
        committed = ThreadEvent()
        original = services.reserve_space

        def write_notice():
            close_old_connections()
            try:
                self.assertTrue(entered.wait(10))
                attempting.set()
                self.notice()
                committed.set()
            finally:
                connections.close_all()

        def reserve_under_guard(**kwargs):
            self.assertTrue(connections["default"].in_atomic_block)
            entered.set()
            self.assertTrue(attempting.wait(10))
            self.assertFalse(committed.is_set(), "The notice writer must wait for the same World lock.")
            return original(**kwargs)

        with ThreadPoolExecutor(max_workers=1) as executor:
            writer = executor.submit(write_notice)
            with patch("orchestration.graphs.services.reserve_space", side_effect=reserve_under_guard):
                outcome, _ = self.outcome(self.graph().invoke(self.intent(supplied)))
            writer.result(timeout=10)
        self.assertTrue(outcome["ok"])
        self.assertTrue(committed.is_set())
        self.assertEqual(Reservation.objects.get(inquiry=self.inquiry).status, "active")

    def test_native_checkpoint_keeps_notice_message_and_old_review_basis_distinct(self):
        supplied = self.context()["context_basis"]
        notice = self.notice()
        config = {"configurable": {"thread_id": self.session.thread_id}}
        with PostgresSaver.from_conn_string(postgres_connection_string()) as saver:
            saver.setup()
            graph = self.graph(saver)
            graph.invoke(self.intent(supplied), config, durability="sync")
            restored = graph.get_state(config).values
            self.assertEqual(restored["reviewed_basis"], supplied)
            self.assertEqual(restored["context_basis"]["notice_frontier"], int(notice["workId"]))
            self.assertTrue(any(message.id == f"work-{notice['workId']}" for message in restored["messages"]))
            replayed = graph.invoke(None, config, durability="sync")
            self.assertEqual(len(replayed["messages"]), len(restored["messages"]))
        self.assertFalse(Reservation.objects.filter(inquiry=self.inquiry).exists())

    def test_added_changed_and_cleared_restrictions_require_notices_atomically(self):
        allocator = session_for(self.world.run_id)
        builder = StateGraph(FreightState)
        builder.add_node("tools", ToolNode(make_tools(allocator), handle_tool_errors=False,
            wrap_tool_call=execute_tool_with_connection_cleanup))
        builder.add_edge(START, "tools")
        builder.add_edge("tools", END)
        graph = builder.compile()
        prior = services.get_world().policy
        count = Event.objects.filter(kind="policy.published").count()
        args = {"expected_revision": services.get_world().allocation_revision,
            "restrictions": [{"inquiryId": self.inquiry.id, "containerId": "C1", "action": "wait", "reason": "Reassess current opportunity."}],
            "summary": "Commercial reassessment.", "notifications": []}
        def publish(call_id):
            return graph.invoke({"messages": [AIMessage(content="", tool_calls=[{
                "name": "publish_policy", "id": call_id, "type": "tool_call", "args": args,
            }])]})
        result, _ = self.outcome(publish("missing-guidance"))
        self.assertEqual(result["code"], "missing_notifications")
        self.assertEqual(services.get_world().policy, prior)
        self.assertEqual(Event.objects.filter(kind="policy.published").count(), count)
        self.assertFalse(WorkItem.objects.exists())
        args["notifications"] = [{"inquiry_id": self.inquiry.id, "instruction": "A new restriction affects this departure. Re-read your own operational facts before considering a hold."}]
        result, _ = self.outcome(publish("corrected-guidance"))
        self.assertTrue(result["ok"])
        self.assertEqual(WorkItem.objects.get().session, self.session)
        args["restrictions"][0]["reason"] = "New evidence changes the reconsideration condition."
        args["notifications"] = []
        result, _ = self.outcome(publish("changed-without-notice"))
        self.assertEqual(result["code"], "missing_notifications")
        args["notifications"] = [{"inquiry_id": self.inquiry.id, "instruction": "The reconsideration condition changed. Re-read your own evidence."}]
        self.assertTrue(self.outcome(publish("changed-with-notice"))[0]["ok"])
        args["restrictions"] = []
        args["notifications"] = []
        result, _ = self.outcome(publish("clear-without-notice"))
        self.assertEqual(result["code"], "missing_notifications")
        self.assertTrue(services.get_world().policy["restrictions"])
        args["notifications"] = [{"inquiry_id": self.inquiry.id, "instruction": "The departure restriction has been cleared. Reassess your own current facts and customer request."}]
        self.assertTrue(self.outcome(publish("clear-with-notice"))[0]["ok"])
        self.assertEqual(services.get_world().policy["restrictions"], [])
        self.assertEqual(WorkItem.objects.count(), 3)
        self.assertFalse(Reservation.objects.filter(inquiry=self.inquiry).exists())
        self.assertFalse(self.inquiry.bookings.exists())
        result, _ = self.outcome(self.graph().invoke(self.intent(self.context()["context_basis"])))
        self.assertTrue(result["ok"])

    def test_arrived_input_changes_allocation_basis_without_waiting_for_a_future_notice(self):
        basis = self.context()["context_basis"]
        other, _ = self.customer("New actual input", volume=1, origin="Mumbai", destination="Dubai")
        result = self.graph().invoke(self.intent(basis))
        self.assertEqual(self.outcome(result)[0]["code"], "review_context_changed")
        self.assertFalse(result["waiting_reason"])
        self.assertEqual(result["context_basis"]["notice_frontier"], 0)
        self.assertFalse(Reservation.objects.filter(inquiry=self.inquiry).exists())

    def test_existing_hold_confirmation_ignores_new_allocation_and_notice_basis(self):
        hold, _ = self.outcome(self.graph().invoke(self.intent(self.context()["context_basis"])))
        reservation = hold["result"]
        self.customer("Later stronger enquiry", volume=5)
        self.notice()
        receipt = services.receive_message(self.run, self.inquiry.chat_id, f"Accept {reservation['id']}. I accept its quoted terms.", command_id())
        call = {"name": "confirm_booking", "id": "protected-confirmation", "type": "tool_call",
            "args": {"reservation_id": reservation["id"], "message_id": receipt["entityId"]}}
        result = self.graph().invoke({"messages": [AIMessage(content="", tool_calls=[call])], "reviewed_basis": {}, "waiting_reason": ""})
        outcome, _ = self.outcome(result)
        self.assertTrue(outcome["ok"])
        self.assertEqual(self.inquiry.bookings.filter(status="confirmed").count(), 1)

    def test_receipt_gap_replays_committed_hold_even_when_new_notice_arrives_before_restart(self):
        config = {"configurable": {"thread_id": self.session.thread_id}}
        basis = self.context()["context_basis"]
        class CrashBeforeToolCheckpoint(RuntimeError):
            pass
        with PostgresSaver.from_conn_string(postgres_connection_string()) as saver:
            saver.setup()
            graph = self.graph(saver)
            put_writes = saver.put_writes
            def crash_before_successful_tool_writes(config, writes, task_id, task_path=""):
                if any(channel == "messages" and any(getattr(message, "type", None) == "tool" for message in value) for channel, value in writes):
                    raise CrashBeforeToolCheckpoint("Domain receipt committed; tool output not yet durable.")
                return put_writes(config, writes, task_id, task_path)
            with patch.object(saver, "put_writes", side_effect=crash_before_successful_tool_writes):
                with self.assertRaises(CrashBeforeToolCheckpoint):
                    graph.invoke(self.intent(basis, "receipt-crash"), config, durability="sync")
            self.assertEqual(Reservation.objects.filter(inquiry=self.inquiry).count(), 1)
            self.notice()
            recovered = graph.invoke(None, config, durability="sync")
            self.assertTrue(self.outcome(recovered)[0]["ok"])
        self.assertEqual(Reservation.objects.filter(inquiry=self.inquiry).count(), 1)

    def test_review_basis_is_not_a_model_controlled_tool_argument(self):
        reserve = next(tool for tool in make_tools(self.session) if tool.name == "reserve_space")
        schema = reserve.tool_call_schema.model_json_schema()
        self.assertEqual(set(schema["properties"]), {"quote_id", "hold_message_id"})
        self.assertIn("hold_message_id", schema["required"])

    def test_closed_enquiry_needs_no_clearing_notification(self):
        receipt = services.receive_message(self.run, self.inquiry.chat_id, "Please withdraw this enquiry.", command_id())
        services.update_requirements(self.run, self.inquiry.id, [receipt["entityId"]], {"status": "closed"}, "Customer withdrew.")
        allocator = session_for(self.world.run_id)
        builder = StateGraph(FreightState)
        builder.add_node("tools", ToolNode(make_tools(allocator), handle_tool_errors=False,
            wrap_tool_call=execute_tool_with_connection_cleanup))
        builder.add_edge(START, "tools")
        builder.add_edge("tools", END)
        result = builder.compile().invoke({"messages": [AIMessage(content="", tool_calls=[{
            "name": "publish_policy", "id": "closed-enquiry", "type": "tool_call", "args": {
                "expected_revision": services.get_world().allocation_revision,
                "restrictions": [], "summary": "No unheld active enquiries remain.", "notifications": [],
            },
        }])]})
        self.assertTrue(self.outcome(result)[0]["ok"])
        self.assertFalse(WorkItem.objects.exists())

    def test_policy_migration_preserves_native_checkpoint_history_and_response_metadata(self):
        from django.db import connection
        from django.db.migrations.executor import MigrationExecutor

        config = {"configurable": {"thread_id": self.session.thread_id}}
        with PostgresSaver.from_conn_string(postgres_connection_string()) as saver:
            saver.setup()
            graph = self.graph(saver)
            graph.invoke(self.intent({}, "pre-migration-native-context"), config, durability="sync")
            before = graph.get_state(config)
            history = [item.config for item in graph.get_state_history(config)]
            ai_messages = [message for message in before.values["messages"] if message.type == "ai"]
            self.assertTrue(ai_messages)
            self.assertTrue(all(not message.response_metadata for message in ai_messages))
            executor = MigrationExecutor(connection)
            targets = executor.loader.graph.leaf_nodes()
            self.addCleanup(lambda: MigrationExecutor(connection).migrate(targets))
            executor.migrate([("freight", "0002_data_driven_lanes")])
            MigrationExecutor(connection).migrate(targets)
            after = graph.get_state(config)
            self.assertEqual(after.config, before.config)
            self.assertEqual(after.values, before.values)
            self.assertEqual([item.config for item in graph.get_state_history(config)], history)
            self.assertTrue(all(not message.response_metadata for message in after.values["messages"] if message.type == "ai"))

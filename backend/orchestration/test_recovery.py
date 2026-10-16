"""Crash-boundary regressions using real native checkpoints, tools and domain activities.

No model responses are mocked: the fixture graph mechanically executes a specified progress
operation and its successor, solely to test LangGraph/inbox recovery rather than allocation.
"""

from unittest.mock import patch
from uuid import uuid4

from django.test import TransactionTestCase, override_settings
from django.utils import timezone
from langchain_core.messages import AIMessage, HumanMessage
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode

from freight import services
from freight.models import Activity, Chat, Inquiry, World
from orchestration.graphs import FreightState, make_tools
from orchestration.models import WorkItem
from orchestration.runtime import session_for
from orchestration.worker import execute_work, postgres_connection_string
from orchestration.test_support import database_node, execute_tool_with_connection_cleanup


class CheckpointCrash(RuntimeError):
    pass


def delivery_fixture_graph(session, saver, interrupt_before=None):
    """Native test graph with observable real tool execution and a real successor action."""
    def prepare(state):
        return {"messages": [AIMessage(content="", tool_calls=[{
            "name": "record_progress", "id": str(uuid4()), "type": "tool_call",
            "args": {"title": f"Recovery action {state['work_id']}", "detail": "Persisted through a native ToolNode."},
        }])]}

    def successor(state):
        services.record_progress(
            run_id=session.run_id, inquiry_id=session.inquiry_id,
            title=f"Recovery successor {state['work_id']}", detail="Native successor actually executed.",
        )
        return {"waiting_reason": "A new external event"}

    builder = StateGraph(FreightState)
    builder.add_node("prepare", prepare)
    builder.add_node("tools", ToolNode(
        make_tools(session), handle_tool_errors=False,
        wrap_tool_call=execute_tool_with_connection_cleanup,
    ))
    builder.add_node("successor", database_node(successor))
    builder.add_edge(START, "prepare")
    builder.add_edge("prepare", "tools")
    builder.add_edge("tools", "successor")
    builder.add_edge("successor", END)
    return builder.compile(checkpointer=saver, interrupt_before=interrupt_before)


@override_settings(PHOENIX_COLLECTOR_ENDPOINT="")
class NativeCheckpointRecoveryTests(TransactionTestCase):
    def setUp(self):
        self.world = World.objects.create(now=timezone.now(), scenario_id="competition")
        chat = Chat.objects.create(run_id=self.world.run_id, shipper="Recovery test")
        inquiry = Inquiry.objects.create(run_id=self.world.run_id, chat=chat)
        self.session = session_for(self.world.run_id, inquiry.id)
        self.connection_string = postgres_connection_string()
        self.config = {"configurable": {"thread_id": self.session.thread_id}}

    def delivery(self, status="running"):
        return WorkItem.objects.create(session=self.session, status=status, deduplication_key=str(uuid4()))

    def native_input(self, item):
        return {"work_id": item.id, "waiting_reason": "", "messages": [HumanMessage(id=f"work-{item.id}", content="Execute the specified recovery-test operation.")]}

    def recover(self, item):
        with patch("orchestration.worker.build_graph", side_effect=delivery_fixture_graph):
            execute_work(item, self.connection_string)
        item.refresh_from_db()
        self.assertEqual(item.status, "done")
        self.assertEqual(Activity.objects.filter(title=f"Recovery action {item.id}").count(), 1)
        self.assertEqual(Activity.objects.filter(title=f"Recovery successor {item.id}").count(), 1)

    def test_input_checkpoint_with_old_visible_work_id_resumes_current_delivery_once(self):
        previous = self.delivery(status="done")
        item = self.delivery()
        with PostgresSaver.from_conn_string(self.connection_string) as saver:
            saver.setup()
            graph = delivery_fixture_graph(self.session, saver)
            graph.invoke(self.native_input(previous), self.config, durability="sync")
            original_put = saver.put

            input_saved = False

            def crash_after_input(config, checkpoint, metadata, new_versions):
                nonlocal input_saved
                # Block the next loop save (and cleanup retries) BEFORE writing it, leaving
                # the actual native input checkpoint as the durable restart boundary.
                if input_saved and metadata["source"] == "loop":
                    raise CheckpointCrash("Stopped after input save, before loop checkpoint write")
                result = original_put(config, checkpoint, metadata, new_versions)
                if metadata["source"] == "input":
                    input_saved = True
                return result

            with patch.object(saver, "put", side_effect=crash_after_input):
                with self.assertRaises(CheckpointCrash):
                    graph.invoke(self.native_input(item), self.config, durability="sync")
            native = saver.get_tuple(self.config)
            self.assertEqual(native.metadata["source"], "input")
            self.assertEqual(native.checkpoint["channel_values"]["work_id"], previous.id)
            self.assertEqual(native.checkpoint["channel_values"][START]["work_id"], item.id)
            self.assertFalse(Activity.objects.filter(title=f"Recovery action {item.id}").exists())
        self.recover(item)

    def test_successful_pending_tool_writes_resume_successor_despite_empty_snapshot_next(self):
        item = self.delivery()
        with PostgresSaver.from_conn_string(self.connection_string) as saver:
            saver.setup()
            graph = delivery_fixture_graph(self.session, saver)
            original_put = saver.put

            def crash_before_tool_successor_checkpoint(config, checkpoint, metadata, new_versions):
                # Native steps: input=-1, START=0, prepare=1, tools=2, successor=3.
                # Keep successful tool pending writes, but prevent the next checkpoint save.
                if metadata["source"] == "loop" and metadata["step"] >= 2:
                    raise CheckpointCrash("Stopped after successful pending tool writes")
                return original_put(config, checkpoint, metadata, new_versions)

            with patch.object(saver, "put", side_effect=crash_before_tool_successor_checkpoint):
                with self.assertRaises(CheckpointCrash):
                    graph.invoke(self.native_input(item), self.config, durability="sync")
            self.assertEqual(Activity.objects.filter(title=f"Recovery action {item.id}").count(), 1)
            self.assertFalse(Activity.objects.filter(title=f"Recovery successor {item.id}").exists())
            native = saver.get_tuple(self.config)
            self.assertTrue(native.pending_writes)
            self.assertEqual(graph.get_state(self.config).next, ())
        self.recover(item)

    def test_completed_native_checkpoint_is_noop_when_inbox_completion_was_interrupted(self):
        item = self.delivery()
        with PostgresSaver.from_conn_string(self.connection_string) as saver:
            saver.setup()
            delivery_fixture_graph(self.session, saver).invoke(self.native_input(item), self.config, durability="sync")
        self.recover(item)

    def test_resumed_earlier_delivery_is_reconciled_before_claimed_delivery_runs(self):
        previous = self.delivery()
        item = self.delivery()
        with PostgresSaver.from_conn_string(self.connection_string) as saver:
            saver.setup()
            graph = delivery_fixture_graph(self.session, saver, interrupt_before=["successor"])
            graph.invoke(self.native_input(previous), self.config, durability="sync")
            self.assertFalse(Activity.objects.filter(title=f"Recovery successor {previous.id}").exists())
        self.recover(item)
        previous.refresh_from_db()
        self.assertEqual(previous.status, "done")
        self.assertEqual(Activity.objects.filter(title=f"Recovery action {previous.id}").count(), 1)
        self.assertEqual(Activity.objects.filter(title=f"Recovery successor {previous.id}").count(), 1)

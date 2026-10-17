import uuid
from datetime import datetime, timedelta, timezone

from django.test import TransactionTestCase
from django.utils import timezone as django_timezone

from orchestration.models import AgentSession, WorkItem
from orchestration.runtime import dispatch_events, notify_inquiry

from . import services
from .api import _revision
from .models import Chat, Event, Inquiry, World
from .observer import observer_snapshot
from .schemas import WorldSnapshot


class ObserverTests(TransactionTestCase):
    def setUp(self):
        self.world = World.objects.create(
            now=datetime(2026, 10, 17, 9, tzinfo=timezone.utc), scenario_id="competition",
        )
        self.chat = Chat.objects.create(run_id=self.world.run_id, shipper="Customer")
        self.inquiry = Inquiry.objects.create(run_id=self.world.run_id, chat=self.chat)

    def event(self, kind="message.received", *, run_id=None, payload=None):
        return Event.objects.create(
            run_id=run_id or self.world.run_id, kind=kind, inquiry_id=self.inquiry.id,
            payload=payload if payload is not None else {"at": services.iso(self.world.now)},
        )

    def session(self, *, kind="orchestrator", run_id=None, status="idle", inquiry_id=None):
        return AgentSession.objects.create(
            run_id=run_id or self.world.run_id, kind=kind, status=status,
            inquiry_id=(inquiry_id or self.inquiry.id) if kind == "inquiry" else None,
        )

    def item(self, session, *, event=None, payload=None, status="queued"):
        return WorkItem.objects.create(
            session=session, event_id=event.id if event else None,
            payload=payload or {}, status=status, deduplication_key=str(uuid.uuid4()),
        )

    def notice(self, *, event=None, key=None):
        return notify_inquiry(
            self.world.run_id, self.inquiry.id, "Refresh your own collection evidence.",
            key or str(uuid.uuid4()), event_id=event.id if event else None,
        )

    def signals(self):
        return observer_snapshot(self.world)["signals"]

    def test_customer_dispatch_is_inbound_and_direct_handler_work_is_not_a_notice(self):
        event = self.event()
        dispatch_events()
        inbound = WorkItem.objects.get(session__kind="orchestrator", event_id=event.id)
        self.assertTrue(WorkItem.objects.filter(session__kind="inquiry", event_id=event.id).exists())
        self.assertEqual(self.signals(), [{
            "id": f"inbound:{inbound.id}", "kind": "event_received",
            "eventKind": "message.received", "inquiryId": self.inquiry.id,
            "at": services.iso(self.world.now), "observedAt": services.iso(inbound.created_at),
            "status": "queued",
        }])

    def test_undispatched_event_does_not_invent_inbound_or_outbound(self):
        self.event()
        self.assertEqual(self.signals(), [])
        self.assertEqual(observer_snapshot(self.world)["status"], "not_started")

    def test_notice_is_exactly_addressed_and_repeated_delivery_keeps_its_id(self):
        second_chat = Chat.objects.create(run_id=self.world.run_id, shipper="Other")
        Inquiry.objects.create(run_id=self.world.run_id, chat=second_chat)
        key = str(uuid.uuid4())
        first = self.notice(key=key)
        replay = self.notice(key=key)
        self.assertTrue(first["queued"])
        self.assertFalse(replay["queued"])
        self.assertEqual(first["workId"], replay["workId"])
        before = self.signals()
        self.assertEqual(len(before), 1)
        self.assertEqual(before[0]["kind"], "notice_sent")
        self.assertEqual(before[0]["id"], f"notice:{first['workId']}")
        self.assertEqual(before[0]["inquiryId"], self.inquiry.id)
        self.assertEqual(before[0]["instruction"], "Refresh your own collection evidence.")
        self.assertIsNone(before[0]["at"])
        WorkItem.objects.filter(pk=first["workId"]).update(status="done", updated_at=django_timezone.now())
        self.world.now += timedelta(hours=1)
        self.world.save(update_fields=["now", "updated_at"])
        after = self.signals()
        self.assertEqual(after[0]["id"], before[0]["id"])
        self.assertEqual(after[0]["observedAt"], before[0]["observedAt"])
        self.assertIsNone(after[0]["at"])
        self.assertEqual(after[0]["status"], "done")

    def test_notice_simulation_time_comes_only_from_originating_event(self):
        event = self.event()
        self.notice(event=event)
        self.assertEqual(self.signals()[0]["at"], event.payload["at"])
        self.world.now += timedelta(days=1)
        self.assertEqual(self.signals()[0]["at"], event.payload["at"])

    def test_previous_runs_cancelled_items_and_cross_run_event_links_are_excluded(self):
        old_run = uuid.uuid4()
        old_session = self.session(run_id=old_run)
        old_event = self.event(run_id=old_run)
        self.item(old_session, event=old_event)
        self.item(self.session(kind="inquiry", run_id=old_run), payload={
            "kind": "orchestrator.notice", "instruction": "Old instruction",
        })
        self.event("policy.published", run_id=old_run, payload={"restrictions": [{
            "inquiryId": self.inquiry.id, "containerId": None, "action": "wait", "reason": "Old",
        }]})
        current_session = self.session()
        self.item(current_session, event=old_event)
        current_event = self.event()
        self.item(current_session, event=current_event, status="cancelled")
        handler = self.session(kind="inquiry")
        self.item(handler, payload={"kind": "orchestrator.notice", "instruction": "Cancelled"}, status="cancelled")
        self.item(handler, event=old_event, payload={"kind": "orchestrator.notice", "instruction": "Stale"})
        self.assertEqual(self.signals(), [])
        current_session.status = "cancelled"
        current_session.save(update_fields=["status", "updated_at"])
        self.item(current_session, event=current_event)
        self.assertEqual(self.signals(), [])

    def test_policy_snapshots_detect_changes_noops_and_clears_without_fake_notices(self):
        initial = {"inquiryId": self.inquiry.id, "containerId": None, "action": "wait", "reason": "Review evidence"}
        other = {"inquiryId": "other", "containerId": "C1", "action": "needs_evidence", "reason": "Collection unknown"}
        policies = [
            [initial, other],
            [dict(other), dict(initial)],
            [{**initial, "reason": "Updated evidence"}, other],
            [{**initial, "reason": "Updated evidence", "revisitAt": "2026-10-17T10:00:00Z"}, other],
            [{**initial, "action": "needs_evidence"}],
            [],
            [],
        ]
        events = [self.event("policy.published", payload={"restrictions": entries}) for entries in policies]
        self.world.policy = {"restrictions": []}
        signals = self.signals()
        self.assertEqual([signal["id"] for signal in signals], [f"policy:{event.id}" for event in events])
        self.assertTrue(all(signal["kind"] == "policy_published" for signal in signals))
        identity = {"inquiryId": self.inquiry.id, "containerId": None}
        self.assertCountEqual(signals[0]["changes"], [
            {**identity, "action": "wait"},
            {"inquiryId": "other", "containerId": "C1", "action": "needs_evidence"},
        ])
        self.assertEqual(signals[1]["changes"], [])
        self.assertEqual(signals[2]["changes"], [{**identity, "action": "wait"}])
        self.assertEqual(signals[3]["changes"], [{**identity, "action": "wait"}])
        self.assertCountEqual(signals[4]["changes"], [
            {**identity, "action": "needs_evidence"},
            {"inquiryId": "other", "containerId": "C1", "action": "cleared"},
        ])
        self.assertEqual(signals[5]["changes"], [{**identity, "action": "cleared"}])
        self.assertEqual(signals[6]["changes"], [])
        self.assertEqual(observer_snapshot(self.world)["restrictions"], [])

    def test_current_restrictions_and_session_state_are_authoritative(self):
        restriction = {"inquiryId": self.inquiry.id, "containerId": None, "action": "wait", "reason": "Current evidence"}
        self.world.policy = {"restrictions": [restriction]}
        session = self.session(status="waiting")
        session.waiting_reason = "Awaiting updated collection evidence."
        session.save(update_fields=["waiting_reason", "updated_at"])
        snapshot = observer_snapshot(self.world)
        self.assertEqual(snapshot["status"], "waiting")
        self.assertEqual(snapshot["waitingReason"], session.waiting_reason)
        self.assertEqual(snapshot["restrictions"], [restriction])
        self.assertEqual(snapshot["signals"], [])

    def test_signals_sort_by_immutable_creation_time_then_stable_id(self):
        event = self.event("policy.published", payload={"restrictions": []})
        item = self.item(self.session(), event=event)
        notice = self.notice()
        created_at = django_timezone.now()
        Event.objects.filter(pk=event.pk).update(created_at=created_at)
        WorkItem.objects.filter(pk__in=[item.pk, notice["workId"]]).update(created_at=created_at)
        signals = self.signals()
        self.assertEqual([signal["id"] for signal in signals], sorted(signal["id"] for signal in signals))
        self.assertEqual(len({signal["id"] for signal in signals}), 3)
        self.assertEqual(self.signals(), signals)

    def test_summary_only_policy_publication_has_no_restriction_change(self):
        restriction = {
            "inquiryId": self.inquiry.id, "containerId": None,
            "action": "wait", "reason": "Reassess current operational evidence.",
        }
        first = services.publish_policy(
            self.world.run_id, self.world.allocation_revision, [restriction], "Initial review",
        )
        second = services.publish_policy(
            self.world.run_id, self.world.allocation_revision, [restriction], "Updated summary",
        )
        repeated = services.publish_policy(
            self.world.run_id, self.world.allocation_revision, [restriction], "Updated summary",
        )
        self.assertTrue(first["changed"])
        self.assertTrue(second["changed"])
        self.assertFalse(repeated["changed"])
        self.world.refresh_from_db()
        signals = self.signals()
        self.assertEqual(len(signals), 2)
        self.assertEqual(signals[0]["changes"], [{
            "inquiryId": self.inquiry.id, "containerId": None, "action": "wait",
        }])
        self.assertEqual(signals[1]["changes"], [])
        self.assertFalse(any(signal["kind"] == "notice_sent" for signal in signals))

    def test_sse_revision_changes_on_dispatch_notice_and_status_without_world_change(self):
        event = self.event()
        before_dispatch = _revision()
        dispatch_events()
        dispatched = _revision()
        self.assertEqual(before_dispatch["revision"], dispatched["revision"])
        self.assertNotEqual(before_dispatch["orchestrationRevision"], dispatched["orchestrationRevision"])
        result = self.notice(event=event)
        notified = _revision()
        self.assertEqual(dispatched["revision"], notified["revision"])
        self.assertNotEqual(dispatched["orchestrationRevision"], notified["orchestrationRevision"])
        WorkItem.objects.filter(pk=result["workId"]).update(status="running", updated_at=django_timezone.now())
        running = _revision()
        self.assertNotEqual(notified["orchestrationRevision"], running["orchestrationRevision"])
        AgentSession.objects.filter(run_id=self.world.run_id).update(heartbeat_at=django_timezone.now())
        self.assertEqual(_revision(), running)

    def test_sse_ignores_old_run_work_and_direct_handler_work(self):
        before = _revision()
        self.item(self.session(kind="inquiry"), event=self.event())
        self.item(self.session(run_id=uuid.uuid4()), event=self.event())
        self.assertEqual(_revision(), before)

    def test_http_snapshot_is_typed_and_reads_do_not_write(self):
        self.notice()
        world_before = World.objects.values().get(pk=1)
        events_before = list(Event.objects.values())
        work_before = list(WorkItem.objects.values())
        sessions_before = list(AgentSession.objects.values())
        response = self.client.get("/api/state")
        self.assertEqual(response.status_code, 200)
        value = response.json()
        validated = WorldSnapshot.model_validate(value)
        self.assertEqual(validated.orchestration.signals[0].kind, "notice_sent")
        self.assertIsNone(value["orchestration"]["signals"][0]["at"])
        self.assertEqual(World.objects.values().get(pk=1), world_before)
        self.assertEqual(list(Event.objects.values()), events_before)
        self.assertEqual(list(WorkItem.objects.values()), work_before)
        self.assertEqual(list(AgentSession.objects.values()), sessions_before)

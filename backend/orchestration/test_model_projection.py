"""Model projections retain commercial facts without UI fixture-control metadata."""
import json
from copy import deepcopy
from uuid import uuid4

from django.test import TestCase

from freight import services
from freight.models import Booking, Event, Quote
from freight.seed import seed_demo
from freight.tests import DomainHelpers, command_id
from orchestration.graphs import load_agent_context
from orchestration.models import WorkItem
from orchestration.runtime import delivery_message, dispatch_events, model_delivery, session_for


class ModelInputProjectionTests(DomainHelpers, TestCase):
    def reset(self, scenario):
        self.world, _ = seed_demo(scenario)
        self.run = str(self.world.run_id)

    def test_all_fixture_model_contexts_keep_ledger_terms_costs_and_real_input_without_setup_metadata(self):
        for scenario in services.SCENARIOS:
            with self.subTest(scenario=scenario):
                self.reset(scenario)
                historical_quote = Quote.objects.filter(run_id=self.run).first()
                stored_terms = deepcopy(historical_quote.terms)
                self.assertEqual(stored_terms["provenance"]["fixture"], scenario)
                shipper = "Customer competition recovery booked collection-delay"
                live, _ = self.customer(shipper, volume="0.5")
                services.prepare_options(self.run, live.id)
                sent = self.offer(live)
                customer_text = "The carton label literally says scenarioId=competition and fixture=recovery."
                services.receive_message(self.run, live.chat_id, customer_text, command_id())
                detail = f"Customer supplied an ordinary operational note mentioning {scenario}."
                activity = services.record_progress(self.run, live.id, "Operational evidence", detail, "evidence")
                allocator_session = session_for(self.world.run_id)
                historical_session = session_for(self.world.run_id, historical_quote.inquiry_id)
                own_session = session_for(self.world.run_id, live.id)
                raw = services.snapshot()
                allocator = load_agent_context(allocator_session, {})["current_context"]
                historical = load_agent_context(historical_session, {})["current_context"]
                own = load_agent_context(own_session, {})["current_context"]

                self.assertEqual(raw["scenarioId"], scenario)
                self.assertEqual(allocator["containers"], raw["containers"])
                self.assertEqual(allocator["bookings"], raw["bookings"])
                self.assertEqual(allocator["reservations"], raw["reservations"])
                self.assertEqual({item["id"]: item for item in allocator["estimates"]}, {item["id"]: item for item in raw["estimates"]})
                self.assertEqual(allocator["commercialPolicy"], own["commercialPolicy"])
                self.assertEqual(own["inquiry"]["shipper"], shipper)
                self.assertIn(customer_text, [message["text"] for message in own["messages"]])
                self.assertIn(customer_text, [message["text"] for message in own["chat"]["messages"]])
                self.assertEqual(next(item["detail"] for item in allocator["activities"] if item["id"] == activity["activityId"]), detail)
                self.assertEqual(allocator["activities"], [item for item in raw["activities"] if item["source"] != "seed"])
                self.assertTrue(any(item["source"] == "seed" for item in raw["activities"]))

                raw_quotes = {quote["id"]: quote for quote in raw["quotes"]}
                for context in (allocator, historical, own):
                    self.assertNotIn("scenarioId", context)
                    for quote in context["quotes"]:
                        expected = deepcopy(raw_quotes[quote["id"]])
                        provenance = expected["terms"].get("provenance")
                        if provenance is not None:
                            del provenance["fixture"]
                        self.assertEqual(quote, expected)
                        self.assertEqual(quote["priceMinor"], raw_quotes[quote["id"]]["priceMinor"])
                self.assertEqual(next(quote for quote in own["quotes"] if quote["id"] == sent["id"]), raw_quotes[sent["id"]])
                projected_history = next(quote for quote in historical["quotes"] if quote["id"] == historical_quote.id)
                self.assertEqual(projected_history["terms"]["provenance"], {
                    "source": "seed", "sourceEventId": stored_terms["provenance"]["sourceEventId"],
                })
                source = Event.objects.get(pk=stored_terms["provenance"]["sourceEventId"])
                self.assertEqual(source.payload["fixture"], scenario)
                self.assertEqual(Booking.objects.get(quote=historical_quote).provenance["fixture"], scenario)
                historical_quote.refresh_from_db()
                self.assertEqual(historical_quote.terms, stored_terms)
                self.assertEqual(services.snapshot(), raw)

    def test_actual_reset_delivery_projects_run_time_revisions_and_keeps_raw_audit_for_all_fixtures(self):
        for scenario in services.SCENARIOS:
            with self.subTest(scenario=scenario):
                self.reset(scenario)
                event = Event.objects.get(run_id=self.run, kind="world.reset")
                raw_event_payload = deepcopy(event.payload)
                self.assertEqual(raw_event_payload["scenarioId"], scenario)
                dispatch_events()
                actual = WorkItem.objects.get(session__run_id=self.run, event_id=event.id)
                historical_quote = Quote.objects.filter(run_id=self.run).first()
                own = WorkItem.objects.create(
                    session=session_for(self.world.run_id, historical_quote.inquiry_id),
                    event_id=event.id, payload=deepcopy(actual.payload), deduplication_key=str(uuid4()),
                )
                for item in (actual, own):
                    raw_delivery = deepcopy(item.payload)
                    projected = model_delivery(item)
                    self.assertEqual(projected, {
                        "kind": "world.reset", "eventId": str(event.id), "inquiryId": item.session.inquiry_id,
                        "payload": {key: raw_event_payload[key] for key in ("runId", "at", "revision", "allocationRevision")},
                    })
                    delivered = json.loads(delivery_message(item).content.split("\n", 1)[1])
                    self.assertEqual(delivered, projected)
                    self.assertNotIn("scenarioId", delivered["payload"])
                    item.refresh_from_db()
                    self.assertEqual(item.payload, raw_delivery)
                    self.assertEqual(item.payload["payload"]["scenarioId"], scenario)
                event.refresh_from_db()
                self.assertEqual(event.payload, raw_event_payload)

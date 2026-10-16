"""Eligibility depends on shipment/provider facts, not actor identity or scheduling."""
from itertools import product

from django.test import TestCase

from freight import services
from freight.models import Activity, Event, Inquiry, Proposal
from freight.seed import seed_demo
from freight.tests import DomainHelpers, command_id


class FixtureNeutralityTests(DomainHelpers, TestCase):
    def reset(self, scenario):
        self.world, _ = seed_demo(scenario)
        self.run = str(self.world.run_id)

    def projection(self, inquiry):
        return {
            "estimates": [{key: value for key, value in estimate.items() if key in {
                "containerId", "status", "warehouseArrivalAt", "confirmByAt",
                "collectionMinor", "handlingMinor", "otherMinor",
            }} for estimate in services.ensure_estimates(self.run, inquiry.id)],
            "proposals": list(Proposal.objects.filter(inquiry=inquiry).order_by("container_id").values(
                "container_id", "complete", "feasible", "price_minor", "cost_minor", "contribution_minor",
            )),
        }

    def test_every_registered_fixture_is_neutral_under_names_chat_receipts_and_assessment_order(self):
        for scenario, names, receipt_reverse, assessment_reverse in product(
            services.SCENARIOS, (("Aster", "Beacon"), ("Beacon", "Aster")), (False, True), (False, True),
        ):
            with self.subTest(scenario=scenario, names=names, receipt_reverse=receipt_reverse, assessment_reverse=assessment_reverse):
                self.reset(scenario)
                chats = [services.create_chat(self.run, command_id(), name)["entityId"] for name in names]
                customers = []
                for chat in reversed(chats) if receipt_reverse else chats:
                    receipt = services.receive_message(self.run, chat, "Collect 0.5 m3 from Singapore to Rotterdam, ready 12 October at 09:00 UTC, deliver by 20 October at 18:00 UTC.", command_id())
                    inquiry = Inquiry.objects.get(chat_id=chat)
                    services.update_requirements(self.run, inquiry.id, [receipt["entityId"]], {
                        "volume": "0.5", "origin": "Singapore", "destination": "Rotterdam", "pickupZone": "Z1",
                        "cargoReadyAt": "2026-10-12T09:00:00Z", "latestDeliveryAt": "2026-10-20T18:00:00Z",
                    }, "Customer supplied complete shipment facts.")
                    customers.append(inquiry)
                for inquiry in reversed(customers) if assessment_reverse else customers:
                    services.prepare_options(self.run, inquiry.id)
                self.assertEqual(self.projection(customers[0]), self.projection(customers[1]))
                for inquiry in customers:
                    self.assertTrue(all(item["status"] == "confirmed" for item in self.projection(inquiry)["estimates"]))
                self.policy(allows=[inquiry.id for inquiry in customers])
                quotes = [services.send_quote(self.run, inquiry.id, "C1", command_id()) for inquiry in customers]
                for inquiry, quote in zip(customers, quotes):
                    # A new commitment legitimately reopens review, but does not alter evidence.
                    self.policy(allows=[customer.id for customer in customers])
                    hold = services.reserve_space(self.run, inquiry.id, quote["id"], command_id())
                    self.assertEqual(hold["status"], "active")

    def test_first_and_later_equivalent_customer_can_reserve_alone_in_every_fixture(self):
        for scenario, later in product(services.SCENARIOS, (False, True)):
            with self.subTest(scenario=scenario, later=later):
                self.reset(scenario)
                if later:
                    ignored, _ = self.customer("Earlier unrelated customer", volume=1, origin="Mumbai", destination="Dubai")
                    services.prepare_options(self.run, ignored.id)
                inquiry, _ = self.customer("Reservable", volume="0.5")
                services.prepare_options(self.run, inquiry.id)
                quote = self.offer(inquiry)
                self.assertEqual(inquiry.estimates.get(container_id="C1").status, "confirmed")
                self.assertEqual(self.hold(inquiry, quote)["status"], "active")

    def test_provider_changes_not_identity_control_evidence_and_preserve_operator_provenance(self):
        first, _ = self.customer("First")
        second, _ = self.customer("Second")
        services.prepare_options(self.run, first.id)
        services.prepare_options(self.run, second.id)
        estimate = first.estimates.get(container_id="C1")
        services.update_estimate(self.run, estimate.id, command_id(), {"status": "provisional", "collectionMinor": 60000})
        estimate.refresh_from_db()
        operator_source = estimate.source_event_ids[0]
        self.assertEqual(Event.objects.get(pk=operator_source).payload["source"], "operator")
        message = services.receive_message(self.run, first.chat_id, "Please answer by 10:00 UTC today.", command_id())["entityId"]
        services.update_requirements(self.run, first.id, [message], {"responseDueAt": "2026-10-12T10:00:00Z"}, "New response constraint.")
        services.prepare_options(self.run, first.id)
        estimate.refresh_from_db()
        self.assertEqual((estimate.status, estimate.collection_minor), ("provisional", 60000))
        self.assertIn(operator_source, estimate.source_event_ids)
        refreshed_source = Event.objects.get(pk=estimate.source_event_ids[-1])
        self.assertEqual(refreshed_source.payload["source"], "seeded-provider")
        self.assertEqual(Activity.objects.get(run_id=self.run, evidence__eventId=refreshed_source.id).source, "system")
        self.assertEqual(second.estimates.get(container_id="C1").status, "confirmed")
        services.update_estimate(self.run, estimate.id, command_id(), {"status": "confirmed"})
        services.prepare_options(self.run, first.id)
        quote = services.send_quote(self.run, first.id, "C1", command_id())
        self.assertEqual(quote["priceMinor"], 80000)
        self.assertEqual(self.hold(first, quote)["status"], "active")

    def test_economics_follow_swapped_material_facts_in_every_fixture(self):
        for scenario, volumes in product(services.SCENARIOS, ((4, 5), (5, 4))):
            with self.subTest(scenario=scenario, volumes=volumes):
                self.reset(scenario)
                customers = [self.customer(name, volume)[0] for name, volume in zip(("Aster", "Beacon"), volumes)]
                for inquiry in reversed(customers):
                    services.prepare_options(self.run, inquiry.id)
                for inquiry, volume in zip(customers, volumes):
                    proposal = inquiry.proposals.get(container_id="C1")
                    self.assertEqual(proposal.price_minor, volume * 12500)
                    self.assertEqual(proposal.cost_minor, 25000 + volume * 2500)
                    self.assertEqual(proposal.contribution_minor, volume * 10000 - 25000)
                    self.assertTrue(proposal.feasible)
                    self.assertEqual(inquiry.estimates.get(container_id="C1").status, "confirmed")

    def test_missing_readiness_and_actual_unsupported_zone_remain_provider_constraints(self):
        for scenario in services.SCENARIOS:
            with self.subTest(scenario=scenario):
                self.reset(scenario)
                inquiry, source = self.customer("Incomplete", interpret=False)
                services.update_requirements(self.run, inquiry.id, [source], {
                    "volume": 1, "origin": "Singapore", "destination": "Rotterdam",
                    "latestDeliveryAt": "2026-10-20T18:00:00Z",
                }, "Customer has not supplied readiness.")
                services.prepare_options(self.run, inquiry.id)
                self.assertEqual(inquiry.estimates.get(container_id="C1").status, "provisional")
                receipt = services.receive_message(self.run, inquiry.chat_id, "Ready 12 October at 09:00; pickup zone UNSUPPORTED.", command_id())
                services.update_requirements(self.run, inquiry.id, [receipt["entityId"]], {
                    "cargoReadyAt": "2026-10-12T09:00:00Z", "pickupZone": "UNSUPPORTED",
                }, "Actual unsupported pickup location.")
                services.prepare_options(self.run, inquiry.id)
                self.assertEqual(inquiry.estimates.get(container_id="C1").status, "unavailable")
                self.assertFalse(inquiry.proposals.get(container_id="C1").feasible)

"""Deterministic domain tests, not claims of exercised model conversations."""

import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
from threading import Barrier
from unittest import skipUnless

from django.db import close_old_connections, connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase

from core.errors import DomainError
from . import services as service
from .models import Booking, Chat, CommandReceipt, ContainerDeparture, Event, FulfilmentEstimate, Inquiry, Message, Proposal, Quote, Reservation, World
from .seed import START, seed_demo


def command_id():
    return str(uuid.uuid4())


class DomainHelpers:
    def setUp(self):
        self.world, _ = seed_demo("competition")
        self.run = str(self.world.run_id)

    def customer(self, name="A", volume=4, *, interpret=True, origin="Singapore", destination="Rotterdam"):
        chat_id = service.create_chat(self.run, command_id(), name)["entityId"]
        received = service.receive_message(self.run, chat_id, f"Please collect {volume} m³ from {origin} to {destination}, pickup zone Z1, ready today at 09:00 UTC; deliver by 20 October at 18:00 UTC.", command_id())
        inquiry = Inquiry.objects.get(chat_id=chat_id)
        if interpret:
            service.update_requirements(self.run, inquiry.id, [received["entityId"]], {"volume": volume, "origin": origin, "destination": destination, "pickupZone": "Z1", "cargoReadyAt": service.iso(START), "latestDeliveryAt": "2026-10-20T18:00:00Z"}, f"{volume} m³ from {origin} to {destination}.")
        return inquiry, received["entityId"]

    def offer(self, inquiry, container="C1", *, confirm=True):
        service.ensure_estimates(self.run, inquiry.id)
        estimate = inquiry.estimates.get(container_id=container)
        if confirm and estimate.status != "confirmed":
            service.update_estimate(self.run, estimate.id, command_id(), {"status": "confirmed"})
        service.record_proposal(self.run, inquiry.id, container)
        return service.send_quote(self.run, inquiry.id, container, command_id())

    def policy(self, allows=(), waits=(), containers=None):
        allows = set(allows)
        waits = set(waits)
        decisions = []
        for inquiry in Inquiry.objects.filter(run_id=self.run).exclude(status__in=["closed", "booked"]):
            action = "allow" if inquiry.id in allows else "wait" if inquiry.id in waits else "needs_evidence"
            decisions.append({"inquiryId": inquiry.id, "containerId": (containers or {}).get(inquiry.id, "C1"), "action": action, "reason": f"Test-reviewed evidence supports {action}."})
        return service.publish_policy(self.run, service.get_world().allocation_revision, decisions, "Reviewed current commercial facts.")

    def hold(self, inquiry, quote):
        self.policy(allows=[inquiry.id], containers={inquiry.id: quote["containerId"]})
        return service.reserve_space(self.run, inquiry.id, quote["id"], command_id())

    def assert_domain_error(self, code, function, *args, **kwargs):
        with self.assertRaises(DomainError) as caught:
            function(*args, **kwargs)
        self.assertEqual(caught.exception.code, code)


class FreightInvariantTests(DomainHelpers, TestCase):
    def test_generated_chat_names_remain_distinct_after_submission(self):
        first = service.create_chat(self.run, command_id())["entityId"]
        service.receive_message(self.run, first, "Please quote 4 m3.", command_id())
        second = service.create_chat(self.run, command_id())["entityId"]
        self.assertNotEqual(Chat.objects.get(pk=first).shipper, Chat.objects.get(pk=second).shipper)

    def test_generated_chat_name_avoids_an_existing_explicit_name(self):
        next_number = Chat.objects.filter(run_id=self.run).count() + 2
        explicit_name = f"Shipper {next_number}"
        service.create_chat(self.run, command_id(), explicit_name)
        generated = service.create_chat(self.run, command_id())["entityId"]
        self.assertNotEqual(Chat.objects.get(pk=generated).shipper, explicit_name)

    def test_empty_chat_is_not_an_enquiry_and_duplicate_command_is_same_entity(self):
        command = command_id()
        before = Inquiry.objects.count()
        first = service.create_chat(self.run, command, "Empty")
        second = service.create_chat(self.run, command, "Empty")
        self.assertEqual(first, second)
        self.assertEqual(Inquiry.objects.count(), before)
        self.assertEqual(Chat.objects.filter(id=first["entityId"]).count(), 1)
        self.assert_domain_error("command_conflict", service.create_chat, self.run, command, "Different")

    def test_quotes_consume_no_capacity_and_do_not_need_review_clearance(self):
        inquiry, _ = self.customer()
        quote = self.offer(inquiry, confirm=False)
        self.assertTrue(service.get_world().review_required)
        state = service.snapshot()
        self.assertEqual(state["containers"][0]["available"], 6)
        self.assertEqual(state["containers"][0]["reserved"], 0)
        self.assertEqual(quote["status"], "sent")
        self.policy(allows=[inquiry.id])
        self.assert_domain_error("unconfirmed_evidence", service.reserve_space, self.run, inquiry.id, quote["id"], command_id())

    def test_new_earlier_deadline_cannot_shorten_existing_hold(self):
        b, _ = self.customer("B", 6)
        hold = self.hold(b, self.offer(b))
        original_expiry = Reservation.objects.get(pk=hold["id"]).expires_at
        a, _ = self.customer("A", 4)
        deadline = service.receive_message(self.run, a.chat_id, "I need a usable offer within two minutes.", command_id())["entityId"]
        service.update_requirements(self.run, a.id, [deadline], {"responseDueAt": service.iso(START + timedelta(minutes=2))}, "Earlier response deadline, no right to preempt B.")
        quote = self.offer(a)
        self.assertEqual(quote["status"], "sent")
        self.assertEqual(Reservation.objects.get(pk=hold["id"]).expires_at, original_expiry)
        self.assertEqual(Reservation.objects.get(pk=hold["id"]).status, "active")
        self.assertEqual(service.snapshot()["containers"][0]["available"], 0)

    def test_timely_quote_can_be_reserved_and_accepted_after_offer_response_deadline(self):
        inquiry, _ = self.customer()
        deadline = service.receive_message(self.run, inquiry.chat_id, "Send me a usable quote by 09:02 UTC.", command_id())["entityId"]
        service.update_requirements(self.run, inquiry.id, [deadline], {"responseDueAt": service.iso(START + timedelta(minutes=2))}, "Offer requested by 09:02 UTC.")
        quote = self.offer(inquiry)
        self.assertEqual(quote["issuedAt"], service.iso(START))
        service.advance_clock(self.run, command_id(), 3)
        acceptance = service.receive_message(self.run, inquiry.chat_id, f"Accept quote {quote['id']}.", command_id())["entityId"]
        service.update_requirements(self.run, inquiry.id, [acceptance], {}, "Customer accepts the timely quote after the offer-response deadline.", interpretation="quote_acceptance")
        proposal = service.record_proposal(self.run, inquiry.id, "C1")
        self.assertTrue(proposal["feasible"])
        hold = self.hold(inquiry, quote)
        self.assertEqual(hold["expiresAt"], service.iso(START + timedelta(minutes=8)))
        booking = service.confirm_booking(self.run, inquiry.id, hold["id"], acceptance, command_id())
        self.assertEqual(booking["status"], "confirmed")
        self.assertEqual(service.snapshot()["containers"][0]["available"], 2)

    def test_missed_first_offer_response_deadline_still_blocks_a_late_quote(self):
        inquiry, _ = self.customer()
        deadline = service.receive_message(self.run, inquiry.chat_id, "Send me a usable quote by 09:02 UTC.", command_id())["entityId"]
        service.update_requirements(self.run, inquiry.id, [deadline], {"responseDueAt": service.iso(START + timedelta(minutes=2))}, "Offer requested by 09:02 UTC.")
        service.advance_clock(self.run, command_id(), 3)
        service.ensure_estimates(self.run, inquiry.id)
        estimate = inquiry.estimates.get(container_id="C1")
        service.update_estimate(self.run, estimate.id, command_id(), {"status": "confirmed"})
        proposal = service.record_proposal(self.run, inquiry.id, "C1")
        self.assertFalse(proposal["feasible"])
        self.assertTrue(any("offer-response deadline" in reason for reason in proposal["reasons"]))
        self.assert_domain_error("infeasible_proposal", service.send_quote, self.run, inquiry.id, "C1", command_id())
        self.assertFalse(Quote.objects.filter(inquiry=inquiry).exists())

    def test_raw_input_blocks_policy_and_old_policy_cannot_clear_new_guard(self):
        inquiry, _ = self.customer()
        self.offer(inquiry)
        old_revision = service.get_world().allocation_revision
        message_id = service.receive_message(self.run, inquiry.chat_id, "The volume is now 5 m³.", command_id())["entityId"]
        self.assert_domain_error("stale_policy", service.publish_policy, self.run, old_revision, [], "Old review")
        self.assert_domain_error("pending_input", self.policy, allows=[inquiry.id])
        service.update_requirements(self.run, inquiry.id, [message_id], {"volume": 5}, "Changed volume")
        self.assertEqual(Inquiry.objects.get(pk=inquiry.id).volume, Decimal("5"))
        self.assertTrue(service.get_world().review_required)

    def test_first_assessment_barrier_does_not_pick_a_winner_or_gate_quotes(self):
        a, _ = self.customer("A", 4)
        self.offer(a)
        b, _ = self.customer("B", 6)
        context = service.get_agent_context(self.run)
        self.assertEqual([(value["inquiryId"], value["containerId"], value["reason"]) for value in context["outstandingAssessments"]], [(b.id, "C1", "missing_proposal")])
        self.assert_domain_error("pending_proposals", self.policy, allows=[a.id])
        self.assertTrue(service.get_world().review_required)
        # Publishing a bounded wait is valid while B investigates, and quoting remains independent.
        self.policy(waits=[a.id, b.id])
        replacement = service.send_quote(self.run, a.id, "C1", command_id())
        self.assertEqual(replacement["status"], "sent")
        self.assertEqual(service.snapshot()["containers"][0]["available"], 6)
        self.assert_domain_error("allocation_restricted", service.reserve_space, self.run, a.id, replacement["id"], command_id())
        # An explicit current incomplete assessment counts: no fabricated provider confirmation
        # and no permanent wait for missing external evidence.
        assessment = service.record_proposal(self.run, b.id, "C1", summary="Collection evidence not yet available.")
        self.assertFalse(assessment["complete"])
        self.assertFalse(service.get_agent_context(self.run)["outstandingAssessments"])
        self.policy(allows=[a.id])
        hold = service.reserve_space(self.run, a.id, replacement["id"], command_id())
        self.assertEqual(hold["volume"], 4)

    def test_stale_requirement_and_estimate_assessments_block_new_permission(self):
        a, _ = self.customer("A", 4)
        b, _ = self.customer("B", 6)
        self.offer(a)
        self.offer(b)
        amendment = service.receive_message(self.run, b.chat_id, "Volume is now 5 m³.", command_id())["entityId"]
        service.update_requirements(self.run, b.id, [amendment], {"volume": 5}, "Customer changed volume.")
        self.assertEqual(service.get_agent_context(self.run)["outstandingAssessments"][0]["reason"], "stale_requirements")
        self.assert_domain_error("pending_proposals", self.policy, allows=[a.id])
        service.ensure_estimates(self.run, b.id)
        service.record_proposal(self.run, b.id, "C1")
        self.policy(allows=[a.id])
        estimate = b.estimates.get(container_id="C1")
        service.update_estimate(self.run, estimate.id, command_id(), {"collectionMinor": 26000})
        self.assertEqual(service.get_agent_context(self.run)["outstandingAssessments"][0]["reason"], "stale_estimate")
        self.assert_domain_error("pending_proposals", self.policy, allows=[a.id])
        service.record_proposal(self.run, b.id, "C1")
        self.assertFalse(service.get_agent_context(self.run)["outstandingAssessments"])
        self.policy(allows=[a.id])

    def test_stale_container_assessments_require_current_comparisons(self):
        a, _ = self.customer("A", 4)
        b, _ = self.customer("B", 6)
        self.offer(a)
        self.offer(b)
        service.update_container(self.run, "C1", command_id(), {"cutoffAt": "2026-10-12T16:30:00Z"})
        outstanding = service.get_agent_context(self.run)["outstandingAssessments"]
        self.assertEqual({value["inquiryId"] for value in outstanding}, {a.id, b.id})
        self.assertTrue(all(value["reason"] == "stale_container" for value in outstanding))
        self.assert_domain_error("pending_proposals", self.policy, allows=[a.id])
        for inquiry in (a, b):
            service.ensure_estimates(self.run, inquiry.id)
            service.record_proposal(self.run, inquiry.id, "C1")
        self.assertFalse(service.get_agent_context(self.run)["outstandingAssessments"])
        self.policy(allows=[a.id])

    def test_known_missing_customer_requirements_do_not_require_an_assessment(self):
        a, _ = self.customer("A", 4)
        self.offer(a)
        b, message_id = self.customer("B", 6, interpret=False)
        service.update_requirements(self.run, b.id, [message_id], {"volume": 6, "origin": "Singapore", "destination": "Rotterdam", "latestDeliveryAt": "2026-10-20T18:00:00Z"}, "Cargo readiness remains unknown; ask customer.")
        self.assertFalse(service.get_agent_context(self.run)["outstandingAssessments"])
        self.policy(allows=[a.id])

    def test_selected_enquiry_does_not_unlock_another_customer(self):
        a, _ = self.customer("A", 4)
        b, _ = self.customer("B", 6)
        qa, qb = self.offer(a), self.offer(b)
        self.policy(allows=[b.id], waits=[a.id])
        self.assert_domain_error("allocation_restricted", service.reserve_space, self.run, a.id, qa["id"], command_id())
        hold = service.reserve_space(self.run, b.id, qb["id"], command_id())
        self.assertEqual(hold["volume"], 6)
        self.assertEqual(service.snapshot()["containers"][0]["available"], 0)

    def test_policy_rejects_aggregate_allow_volume_that_exceeds_current_headroom(self):
        a, _ = self.customer("A", 4)
        b, _ = self.customer("B", 5)
        self.offer(a)
        self.offer(b)
        with self.assertRaises(DomainError) as caught:
            self.policy(allows=[a.id, b.id])
        self.assertEqual(caught.exception.code, "allocation_capacity_conflict")
        self.assertIn("totals 9.000 m³", caught.exception.message)
        self.assertIn("available capacity is 6.000 m³", caught.exception.message)
        self.assertTrue(service.get_world().review_required)
        self.assertFalse(Reservation.objects.filter(status="active").exists())
        self.policy(allows=[b.id], waits=[a.id])
        self.assertFalse(service.get_world().review_required)

    def test_existing_hold_and_booking_are_not_double_counted_as_new_grants(self):
        a, _ = self.customer("A", 4)
        qa = self.offer(a)
        held = self.hold(a, qa)
        b, _ = self.customer("B", 2)
        qb = self.offer(b)
        decisions = [
            {"inquiryId": a.id, "containerId": "C1", "action": "allow", "reason": "Preserve A's existing commitment."},
            {"inquiryId": b.id, "containerId": "C1", "action": "allow", "reason": "Allocate only the remaining 2 m³."},
            {"inquiryId": "I-SEED-01", "containerId": "C1", "action": "allow", "reason": "Preserve the already-booked historical shipment."},
        ]
        service.publish_policy(self.run, service.get_world().allocation_revision, decisions, "Only B consumes new headroom.")
        new_hold = service.reserve_space(self.run, b.id, qb["id"], command_id())
        self.assertEqual(new_hold["volume"], 2)
        self.assertEqual(Reservation.objects.get(pk=held["id"]).status, "active")
        container = service.snapshot()["containers"][0]
        self.assertEqual((container["booked"], container["reserved"], container["available"]), (24, 6, 0))

    def test_new_allocation_permission_must_name_one_concrete_departure(self):
        inquiry, _ = self.customer()
        self.offer(inquiry)
        self.assert_domain_error(
            "allocation_capacity_conflict", service.publish_policy, self.run,
            service.get_world().allocation_revision,
            [{"inquiryId": inquiry.id, "containerId": None, "action": "allow", "reason": "Unbounded global permission."}],
            "Invalid global permission.",
        )
        self.world, _ = seed_demo("collection-delay")
        self.run = str(self.world.run_id)
        inquiry, _ = self.customer()
        self.offer(inquiry, "C1")
        self.offer(inquiry, "C2")
        self.assert_domain_error(
            "allocation_capacity_conflict", service.publish_policy, self.run,
            service.get_world().allocation_revision,
            [{"inquiryId": inquiry.id, "containerId": container, "action": "allow", "reason": "Ambiguous alternative permission."} for container in ("C1", "C2")],
            "Must choose one departure, not race between alternatives.",
        )

    def test_reservation_idempotency_and_conversion_do_not_double_consume(self):
        inquiry, _ = self.customer()
        quote = self.offer(inquiry)
        self.policy(allows=[inquiry.id])
        command = command_id()
        first = service.reserve_space(self.run, inquiry.id, quote["id"], command)
        self.assertEqual(first, service.reserve_space(self.run, inquiry.id, quote["id"], command))
        self.assertEqual(Reservation.objects.filter(status="active").count(), 1)
        acceptance = service.receive_message(self.run, inquiry.chat_id, f"Accept {first['id']}", command_id())["entityId"]
        booking_command = command_id()
        booking = service.confirm_booking(self.run, inquiry.id, first["id"], acceptance, booking_command)
        self.assertEqual(booking, service.confirm_booking(self.run, inquiry.id, first["id"], acceptance, booking_command))
        # A different command with the same receipt is still duplicate-safe.
        self.assertEqual(booking, service.confirm_booking(self.run, inquiry.id, first["id"], acceptance, command_id()))
        state = service.snapshot()["containers"][0]
        self.assertEqual((state["booked"], state["reserved"], state["available"]), (28, 0, 2))
        service.advance_clock(self.run, command_id(), 10)
        self.assertEqual(service.snapshot()["containers"][0]["available"], 2)
        self.assertEqual(Booking.objects.filter(reservation_id=first["id"]).count(), 1)

    def test_timely_unclassified_receipt_protects_capacity_after_expiry(self):
        inquiry, _ = self.customer()
        quote = self.offer(inquiry)
        hold = self.hold(inquiry, quote)
        service.advance_clock(self.run, command_id(), 4)
        acceptance = service.receive_message(self.run, inquiry.chat_id, f"Accept {hold['id']}", command_id())["entityId"]
        service.advance_clock(self.run, command_id(), 2)
        self.assertEqual(Reservation.objects.get(pk=hold["id"]).status, "active")
        self.assertEqual(service.snapshot()["containers"][0]["available"], 2)
        self.assertTrue(service.get_world().review_required)
        booking = service.confirm_booking(self.run, inquiry.id, hold["id"], acceptance, command_id())
        self.assertEqual(booking["status"], "confirmed")
        self.assertEqual(service.snapshot()["containers"][0]["available"], 2)

    def test_later_decline_cannot_preempt_an_earlier_unresolved_acceptance(self):
        inquiry, _ = self.customer()
        hold = self.hold(inquiry, self.offer(inquiry))
        acceptance = service.receive_message(self.run, inquiry.chat_id, f"Accept {hold['id']}", command_id())["entityId"]
        decline = service.receive_message(self.run, inquiry.chat_id, f"Decline {hold['id']}", command_id())["entityId"]
        service.advance_clock(self.run, command_id(), 6)
        self.assert_domain_error("earlier_pending_input", service.release_reservation, self.run, inquiry.id, hold["id"], decline, command_id())
        service.confirm_booking(self.run, inquiry.id, hold["id"], acceptance, command_id())
        self.assertEqual(Reservation.objects.get(pk=hold["id"]).status, "converted")
        self.assert_domain_error("inactive_reservation", service.release_reservation, self.run, inquiry.id, hold["id"], decline, command_id())
        self.assertEqual(service.snapshot()["containers"][0]["available"], 2)

    def test_acknowledgement_resolves_protection_and_expiry_once(self):
        inquiry, _ = self.customer()
        hold = self.hold(inquiry, self.offer(inquiry))
        message_id = service.receive_message(self.run, inquiry.chat_id, "Thanks, I am still considering.", command_id())["entityId"]
        service.advance_clock(self.run, command_id(), 5)
        self.assertEqual(Reservation.objects.get(pk=hold["id"]).status, "active")
        service.update_requirements(self.run, inquiry.id, [message_id], {}, "No acceptance; customer still considering.")
        self.assertEqual(Reservation.objects.get(pk=hold["id"]).status, "expired")
        self.assertEqual(service.snapshot()["containers"][0]["available"], 6)
        self.assertEqual(Event.objects.filter(kind="reservation.expired").count(), 1)
        service.advance_clock(self.run, command_id(), 5)
        self.assertEqual(Event.objects.filter(kind="reservation.expired").count(), 1)

    def test_acceptance_exactly_at_expiry_is_late(self):
        inquiry, _ = self.customer()
        hold = self.hold(inquiry, self.offer(inquiry))
        early = service.receive_message(self.run, inquiry.chat_id, "Considering.", command_id())["entityId"]
        service.advance_clock(self.run, command_id(), 5)
        late = service.receive_message(self.run, inquiry.chat_id, f"Accept {hold['id']}", command_id())["entityId"]
        self.assert_domain_error("late_acceptance", service.confirm_booking, self.run, inquiry.id, hold["id"], late, command_id())
        service.update_requirements(self.run, inquiry.id, [early, late], {}, "Acceptance was late; no booking.")
        self.assertEqual(Reservation.objects.get(pk=hold["id"]).status, "expired")
        self.assertFalse(Booking.objects.filter(reservation_id=hold["id"]).exists())

    def test_customer_cannot_accept_another_customers_hold(self):
        a, _ = self.customer("A")
        hold = self.hold(a, self.offer(a))
        b, b_message = self.customer("B")
        self.assert_domain_error("invalid_reservation", service.confirm_booking, self.run, b.id, hold["id"], b_message, command_id())
        self.assert_domain_error("invalid_evidence", service.confirm_booking, self.run, a.id, hold["id"], b_message, command_id())

    def test_unreserved_quote_intent_requires_allocation_before_booking(self):
        inquiry, _ = self.customer()
        quote = self.offer(inquiry)
        acceptance = service.receive_message(self.run, inquiry.chat_id, f"Accept quote {quote['id']}", command_id())["entityId"]
        service.update_requirements(self.run, inquiry.id, [acceptance], {}, "Customer accepts original quote terms, no space held yet.", interpretation="quote_acceptance")
        self.assertFalse(Booking.objects.filter(inquiry=inquiry).exists())
        self.assert_domain_error("allocation_review", service.reserve_space, self.run, inquiry.id, quote["id"], command_id())
        hold = self.hold(inquiry, quote)
        service.advance_clock(self.run, command_id(), 6)
        self.assertEqual(Reservation.objects.get(pk=hold["id"]).status, "active")
        service.confirm_booking(self.run, inquiry.id, hold["id"], acceptance, command_id())
        self.assertEqual(service.snapshot()["containers"][0]["available"], 2)

    def test_expired_holds_cannot_auto_renew_without_fresh_customer_interest(self):
        inquiry, _ = self.customer()
        quote = self.offer(inquiry)
        self.hold(inquiry, quote)
        service.advance_clock(self.run, command_id(), 5)
        self.policy(allows=[inquiry.id])
        self.assert_domain_error("fresh_interest_required", service.reserve_space, self.run, inquiry.id, quote["id"], command_id())
        fresh = service.receive_message(self.run, inquiry.chat_id, "Please try to reserve again; I still want this shipment.", command_id())["entityId"]
        service.update_requirements(self.run, inquiry.id, [fresh], {}, "New customer request to reserve again.")
        self.policy(allows=[inquiry.id])
        renewed = service.reserve_space(self.run, inquiry.id, quote["id"], command_id(), renewal_message_id=fresh)
        self.assertEqual(renewed["status"], "active")
        self.assertEqual(Reservation.objects.filter(inquiry=inquiry, status="active").count(), 1)

    def test_changed_estimate_or_requirements_invalidates_unreserved_quote(self):
        inquiry, _ = self.customer()
        quote = self.offer(inquiry)
        estimate = inquiry.estimates.get(container_id="C1")
        previous_history_length = len(estimate.history)
        service.update_estimate(self.run, estimate.id, command_id(), {"collectionMinor": 26000})
        self.assert_domain_error("pending_proposals", self.policy, allows=[inquiry.id])
        service.record_proposal(self.run, inquiry.id, "C1")
        self.policy(allows=[inquiry.id])
        self.assert_domain_error("stale_quote", service.reserve_space, self.run, inquiry.id, quote["id"], command_id())
        estimate.refresh_from_db()
        self.assertEqual(len(estimate.history), previous_history_length + 1)
        self.assertEqual(Quote.objects.get(pk=quote["id"]).cost_snapshot["collectionMinor"], 25000)

    def test_reads_unchanged_proposals_and_progress_do_not_reopen_review(self):
        inquiry, original = self.customer()
        self.offer(inquiry)
        self.policy(allows=[inquiry.id])
        revision = service.get_world().allocation_revision
        events = Event.objects.count()
        service.ensure_estimates(self.run, inquiry.id)
        service.record_proposal(self.run, inquiry.id, "C1", summary="Alternative wording only")
        service.update_requirements(self.run, inquiry.id, [original], {}, "Duplicate interpretation")
        self.assertEqual(Event.objects.count(), events)
        service.record_progress(self.run, inquiry.id, "Waiting", "Bounded event-driven wait")
        self.assertEqual(service.get_world().allocation_revision, revision)
        self.assertFalse(service.get_world().review_required)

    def test_recovery_cancellation_releases_once_and_fresh_evidence_can_reserve(self):
        self.world, _ = seed_demo("recovery")
        self.run = str(self.world.run_id)
        inquiry, _ = self.customer()
        quote = self.offer(inquiry)
        self.assertEqual(service.snapshot()["containers"][0]["available"], 2)
        self.assertFalse(Reservation.objects.filter(inquiry=inquiry, status="active").exists())
        cancel_command = command_id()
        first = service.cancel_booking(self.run, "BK-02", cancel_command)
        self.assertEqual(first, service.cancel_booking(self.run, "BK-02", cancel_command))
        self.assertEqual(service.snapshot()["containers"][0]["available"], 5)
        self.assertEqual(Inquiry.objects.get(pk="I-SEED-02").closed_reason, "booking_cancelled")
        self.hold(inquiry, quote)
        self.assertEqual(service.snapshot()["containers"][0]["available"], 1)

    def test_option_refresh_keeps_rejected_departure_assessed_before_reserving_alternative(self):
        self.world, _ = seed_demo("collection-delay")
        self.run = str(self.world.run_id)
        inquiry, _ = self.customer()
        service.prepare_options(self.run, inquiry.id)
        estimate = inquiry.estimates.get(container_id="C1")
        service.update_estimate(self.run, estimate.id, command_id(), {
            "status": "confirmed", "warehouseArrivalAt": "2026-10-12T18:00:00Z",
        })
        self.assertTrue(service.get_agent_context(self.run)["outstandingAssessments"])
        options = service.prepare_options(self.run, inquiry.id)
        proposals = {value["containerId"]: value for value in options["proposals"]}
        self.assertEqual(set(proposals), {"C1", "C2"})
        self.assertFalse(proposals["C1"]["feasible"])
        self.assertTrue(proposals["C2"]["feasible"])
        self.assertFalse(service.get_agent_context(self.run)["outstandingAssessments"])
        quote = service.send_quote(self.run, inquiry.id, "C2", command_id())
        service.publish_policy(self.run, service.get_world().allocation_revision, [
            {"inquiryId": inquiry.id, "containerId": "C1", "action": "wait", "reason": "Confirmed collection misses cutoff."},
            {"inquiryId": inquiry.id, "containerId": "C2", "action": "allow", "reason": "Collection and delivery meet the request."},
        ], "The alternate departure is supported by current evidence.")
        hold = service.reserve_space(self.run, inquiry.id, quote["id"], command_id())
        self.assertEqual(hold["containerId"], "C2")
        self.assertFalse(Reservation.objects.filter(inquiry=inquiry, container_id="C1").exists())

    def test_collection_delay_requires_feasible_alternative_and_preserves_history(self):
        self.world, _ = seed_demo("collection-delay")
        self.run = str(self.world.run_id)
        inquiry, _ = self.customer()
        q1 = self.offer(inquiry)
        estimate = inquiry.estimates.get(container_id="C1")
        service.update_estimate(self.run, estimate.id, command_id(), {"warehouseArrivalAt": "2026-10-12T17:00:00Z"})
        proposal = service.record_proposal(self.run, inquiry.id, "C1")
        self.assertFalse(proposal["feasible"])
        self.assert_domain_error("infeasible_proposal", service.send_quote, self.run, inquiry.id, "C1", command_id())
        q2 = self.offer(inquiry, "C2")
        decisions = [{"inquiryId": inquiry.id, "containerId": "C1", "action": "needs_evidence", "reason": "Collection misses cutoff."}, {"inquiryId": inquiry.id, "containerId": "C2", "action": "allow", "reason": "Confirmed collection and arrival fit deadline."}]
        service.publish_policy(self.run, service.get_world().allocation_revision, decisions, "Choose feasible C2 only.")
        hold = service.reserve_space(self.run, inquiry.id, q2["id"], command_id())
        self.assertEqual(hold["containerId"], "C2")
        self.assertEqual(Quote.objects.get(pk=q1["id"]).terms["departureAt"], "2026-10-13T06:00:00Z")

    def test_missing_readiness_and_unprofitable_budget_never_make_firm_offer(self):
        inquiry, message_id = self.customer(interpret=False)
        service.update_requirements(self.run, inquiry.id, [message_id], {"volume": 4, "origin": "Singapore", "destination": "Rotterdam", "latestDeliveryAt": "2026-10-20T18:00:00Z", "budgetMinor": 30000}, "Missing readiness and insufficient budget")
        service.ensure_estimates(self.run, inquiry.id)
        proposal = service.record_proposal(self.run, inquiry.id, "C1")
        self.assertFalse(proposal["complete"])
        self.assertFalse(proposal["feasible"])
        self.assertLess(proposal["contributionMinor"], 10000)
        self.assert_domain_error("infeasible_proposal", service.send_quote, self.run, inquiry.id, "C1", command_id())

    def test_reset_isolation_receipt_replay_and_seed_if_empty_preserves_work(self):
        inquiry, _ = self.customer()
        command = command_id()
        old_run = self.run
        result = service.reset_world(old_run, command, "booked")
        self.assertNotEqual(result["runId"], old_run)
        self.assertEqual(result, service.reset_world(old_run, command, "booked"))
        self.assert_domain_error("stale_run", service.send_reply, old_run, inquiry.id, "Old model output", command_id())
        world, changed = seed_demo("recovery", if_empty=True)
        self.assertFalse(changed)
        self.assertEqual(str(world.run_id), result["runId"])
        self.assertEqual(world.scenario_id, "booked")
        self.assertEqual(service.snapshot()["containers"][0]["available"], 1)
        self.assertTrue(Event.objects.filter(run_id=old_run).exists())
        self.assertTrue(CommandReceipt.objects.filter(run_id=old_run, command_id=command).exists())
        self.assertFalse(Message.objects.filter(source="agent").exists())
        self.assertEqual(Booking.objects.filter(status="confirmed").count(), 2)
        self.assertTrue(all(value.provenance["source"] == "seed" for value in Booking.objects.all()))

    def test_each_fixture_is_repeatable_coherent_and_has_no_seeded_agent_replies(self):
        for scenario, available in (("competition", 6), ("recovery", 2), ("booked", 1), ("collection-delay", 5)):
            with self.subTest(scenario=scenario):
                first_world, _ = seed_demo(scenario)
                first_run = first_world.run_id
                self.assertEqual(service.snapshot()["containers"][0]["available"], available)
                containers = {value["id"]: value for value in service.snapshot()["containers"]}
                self.assertEqual((containers["C3"]["origin"], containers["C3"]["destination"], containers["C3"]["available"]), ("Mumbai", "Dubai", 30))
                self.assertEqual((containers["C4"]["origin"], containers["C4"]["destination"], containers["C4"]["available"]), ("Shanghai", "Hamburg", 30))
                self.assertEqual(set(service.get_agent_context(str(first_run))["demandProfiles"]), {"R1", "R2", "R3"})
                self.assertFalse(Message.objects.filter(sender="forwarder").exists())
                self.assertFalse(Inquiry.objects.exclude(status="booked").exists())
                for booking in Booking.objects.all():
                    self.assertEqual(booking.reservation.status, "converted")
                    self.assertEqual(booking.volume, booking.reservation.volume)
                    self.assertEqual(booking.quote_id, booking.reservation.quote_id)
                    self.assertLess(booking.acceptance_message.received_at, booking.reservation.expires_at)
                second_world, _ = seed_demo(scenario)
                self.assertNotEqual(second_world.run_id, first_run)
                self.assertEqual(service.snapshot()["containers"][0]["available"], available)
                service.advance_clock(str(second_world.run_id), command_id(), 10)
                self.assertEqual(service.snapshot()["containers"][0]["available"], available)

    def test_own_agent_context_never_leaks_other_customer_transcript(self):
        a, _ = self.customer("Private A")
        b, _ = self.customer("Private B")
        service.receive_message(self.run, b.chat_id, "Confidential codeword GREEN-PLATYPUS", command_id())
        context = service.get_agent_context(self.run, a.id)
        import json
        self.assertNotIn("GREEN-PLATYPUS", json.dumps(context))
        self.assertNotIn("Private B", json.dumps(context))

    def test_comparative_policy_rationale_stays_global_not_in_customer_context_or_errors(self):
        import json

        a, _ = self.customer("A", 4)
        b, _ = self.customer("B", 5)
        qa = self.offer(a)
        self.offer(b)
        rationale = "INTERNAL-COMPARISON: B contributes more than A, so prioritize B's commercially stronger shipment."
        revisit_at = service.iso(START + timedelta(minutes=7))
        decisions = [
            {"inquiryId": a.id, "containerId": "C1", "action": "wait", "reason": rationale, "revisitAt": revisit_at},
            {"inquiryId": b.id, "containerId": "C1", "action": "allow", "reason": rationale},
        ]
        service.publish_policy(self.run, service.get_world().allocation_revision, decisions, rationale)
        global_context = service.get_agent_context(self.run)
        self.assertIn(rationale, json.dumps(global_context))
        own = service.get_agent_context(self.run, a.id)
        self.assertNotIn("INTERNAL-COMPARISON", json.dumps(own))
        own_decision = own["policy"]["decisions"][0]
        self.assertEqual(own_decision["action"], "wait")
        self.assertEqual(own_decision["containerId"], "C1")
        self.assertEqual(own_decision["revisitAt"], revisit_at)
        self.assertFalse(own_decision["eligible"])
        self.assertEqual(own_decision["reason"], "Reservation is not currently authorized for this enquiry.")
        permitted = service.get_agent_context(self.run, b.id)
        self.assertTrue(permitted["policy"]["decisions"][0]["eligible"])
        self.assertNotIn("INTERNAL-COMPARISON", json.dumps(permitted))
        with self.assertRaises(DomainError) as caught:
            service.reserve_space(self.run, a.id, qa["id"], command_id())
        self.assertEqual(caught.exception.code, "allocation_restricted")
        self.assertEqual(caught.exception.message, "Reservation is not currently authorized for this enquiry.")
        self.assertNotIn("INTERNAL-COMPARISON", caught.exception.message)


class LaneBoundaryTests(DomainHelpers, TestCase):
    def test_missing_endpoints_are_nullable_and_have_no_candidates_or_provider_evidence(self):
        inquiry, message = self.customer(interpret=False)
        service.update_requirements(self.run, inquiry.id, [message], {
            "volume": 4, "cargoReadyAt": service.iso(START), "latestDeliveryAt": "2026-10-20T18:00:00Z",
        }, "Endpoints not supplied.")
        context = service.get_agent_context(self.run, inquiry.id)
        self.assertIsNone(context["requirements"]["origin"])
        self.assertIsNone(context["requirements"]["destination"])
        self.assertEqual(context["candidates"], [])
        self.assertEqual(context["containers"], [])
        self.assertEqual(context["demandProfiles"], {})
        self.assertEqual({route["route"] for route in context["availableRoutes"]}, {"R1", "R2", "R3"})
        self.assertEqual(service.ensure_estimates(self.run, inquiry.id), [])
        proposal = service.record_proposal(self.run, inquiry.id, "C1")
        self.assertFalse(proposal["complete"])
        self.assert_domain_error("infeasible_proposal", service.send_quote, self.run, inquiry.id, "C1", command_id())
        self.assertFalse(Reservation.objects.filter(inquiry=inquiry).exists())
        self.assert_domain_error("allocation_capacity_conflict", self.policy, allows=[inquiry.id])
        payload = self.client.get("/api/state").json()
        saved = next(item for item in payload["inquiries"] if item["id"] == inquiry.id)
        self.assertIsNone(saved["origin"])
        self.assertIsNone(saved["destination"])
        message = service.receive_message(self.run, inquiry.chat_id, "Origin Mumbai, destination Dubai.", command_id())["entityId"]
        service.update_requirements(self.run, inquiry.id, [message], {"origin": "Mumbai", "destination": "Dubai"}, "Endpoints supplied.")
        quote = self.offer(inquiry, "C3")
        hold = self.hold(inquiry, quote)
        self.assertEqual(hold["containerId"], "C3")
        self.assertEqual(hold["expiresAt"], service.iso(START + timedelta(minutes=5)))

    def test_matching_is_normalized_directional_and_never_fuzzy(self):
        inquiry, _ = self.customer(origin="  mUMBAI  ", destination="  dUbAi ")
        self.assertEqual([item["id"] for item in service.get_agent_context(self.run, inquiry.id)["candidates"]], ["C3"])
        self.assertEqual([item["containerId"] for item in service.ensure_estimates(self.run, inquiry.id)], ["C3"])
        for origin, destination in (("Dubai", "Mumbai"), ("Mumba", "Dubai"), ("Mumbai", "Unsupported")):
            with self.subTest(origin=origin, destination=destination):
                message = service.receive_message(self.run, inquiry.chat_id, f"Amend to {origin} -> {destination}", command_id())["entityId"]
                service.update_requirements(self.run, inquiry.id, [message], {"origin": origin, "destination": destination}, "Customer endpoints retained.")
                self.assertEqual(service.get_agent_context(self.run, inquiry.id)["candidates"], [])
                self.assertEqual(service.ensure_estimates(self.run, inquiry.id), [])
                saved = Inquiry.objects.get(pk=inquiry.id)
                self.assertEqual((saved.origin, saved.destination), (origin, destination))
        # Ordinary text, not a city registry; interior whitespace normalizes too.
        ContainerDeparture.objects.filter(pk="C3").update(origin="New   Port", destination="Other Port")
        message = service.receive_message(self.run, inquiry.chat_id, "New Port to Other Port", command_id())["entityId"]
        service.update_requirements(self.run, inquiry.id, [message], {"origin": " new  PORT ", "destination": "OTHER    port"}, "Exact normalized text.")
        self.assertEqual([item["id"] for item in service.get_agent_context(self.run, inquiry.id)["candidates"]], ["C3"])

    def test_unsupported_lane_cannot_quote_hold_or_block_other_lane_assessments(self):
        unknown, _ = self.customer("Unsupported", origin="Atlantis", destination="Dubai")
        known, _ = self.customer("Supported", origin="Shanghai", destination="Hamburg")
        quote = self.offer(known, "C4")
        self.assertEqual(service.ensure_estimates(self.run, unknown.id), [])
        proposal = service.record_proposal(self.run, unknown.id, "C4")
        self.assertFalse(proposal["feasible"])
        self.assert_domain_error("infeasible_proposal", service.send_quote, self.run, unknown.id, "C4", command_id())
        self.assertFalse(service.get_agent_context(self.run)["outstandingAssessments"])
        self.policy(allows=[known.id], containers={known.id: "C4"})
        hold = service.reserve_space(self.run, known.id, quote["id"], command_id())
        self.assertEqual(hold["containerId"], "C4")
        self.assertFalse(Quote.objects.filter(inquiry=unknown).exists())
        self.assertFalse(Reservation.objects.filter(inquiry=unknown).exists())
        payload = self.client.get("/api/state").json()
        saved = next(item for item in payload["inquiries"] if item["id"] == unknown.id)
        self.assertEqual((saved["origin"], saved["destination"]), ("Atlantis", "Dubai"))

    def test_separate_lanes_quote_reserve_and_book_without_sharing_capacity(self):
        a, _ = self.customer("Mumbai customer", 4, origin="Mumbai", destination="Dubai")
        b, _ = self.customer("Shanghai customer", 5, origin="Shanghai", destination="Hamburg")
        qa, qb = self.offer(a, "C3"), self.offer(b, "C4")
        for inquiry, quote, container, origin, destination, route in (
            (a, qa, "C3", "Mumbai", "Dubai", "R2"),
            (b, qb, "C4", "Shanghai", "Hamburg", "R3"),
        ):
            with self.subTest(container=container):
                self.assertEqual((quote["origin"], quote["destination"], quote["terms"]["route"]), (origin, destination, route))
                self.assertIn(f"from {origin} to {destination}", quote["terms"]["scope"])
                self.assertNotIn("Singapore", quote["terms"]["scope"])
                self.assertNotIn("Rotterdam", quote["terms"]["scope"])
                context = service.get_agent_context(self.run, inquiry.id)
                self.assertEqual(set(context["demandProfiles"]), {route})
                self.assertEqual({item["containerId"] for item in context["estimates"]}, {container})
        self.policy(allows=[a.id, b.id], containers={a.id: "C3", b.id: "C4"})
        ha = service.reserve_space(self.run, a.id, qa["id"], command_id())
        # The coarse world review guard remains; it does not confuse lane capacity.
        self.assert_domain_error("allocation_review", service.reserve_space, self.run, b.id, qb["id"], command_id())
        self.policy(allows=[b.id], containers={b.id: "C4"})
        hb = service.reserve_space(self.run, b.id, qb["id"], command_id())
        for inquiry, hold in ((a, ha), (b, hb)):
            message = service.receive_message(self.run, inquiry.chat_id, f"Accept {hold['id']}", command_id())["entityId"]
            booking = service.confirm_booking(self.run, inquiry.id, hold["id"], message, command_id())
            self.assertEqual(booking["containerId"], hold["containerId"])
        payload = self.client.get("/api/state").json()
        containers = {item["id"]: item for item in payload["containers"]}
        self.assertEqual((containers["C1"]["available"], containers["C3"]["available"], containers["C4"]["available"]), (6, 26, 25))
        self.assertEqual((containers["C3"]["origin"], containers["C3"]["destination"]), ("Mumbai", "Dubai"))
        quote = next(item for item in payload["quotes"] if item["id"] == qb["id"])
        self.assertEqual((quote["origin"], quote["destination"]), ("Shanghai", "Hamburg"))

    def test_cross_lane_proposal_and_policy_cannot_authorize_wrong_departure(self):
        inquiry, _ = self.customer(origin="Mumbai", destination="Dubai")
        self.offer(inquiry, "C3")
        bad = service.record_proposal(self.run, inquiry.id, "C1")
        self.assertFalse(bad["feasible"])
        self.assert_domain_error("infeasible_proposal", service.send_quote, self.run, inquiry.id, "C1", command_id())
        self.assert_domain_error("allocation_capacity_conflict", self.policy, allows=[inquiry.id])
        self.assertFalse(Reservation.objects.filter(inquiry=inquiry).exists())

    def test_reservation_requires_immutable_quote_endpoints_to_match_the_departure(self):
        inquiry, _ = self.customer(origin="Mumbai", destination="Dubai")
        quote = self.offer(inquiry, "C3")
        self.policy(allows=[inquiry.id], containers={inquiry.id: "C3"})
        saved = Quote.objects.get(pk=quote["id"])
        saved.terms = {**saved.terms, "origin": "Shanghai", "destination": "Hamburg"}
        saved.save(update_fields=["terms"])
        self.assert_domain_error("stale_quote", service.reserve_space, self.run, inquiry.id, quote["id"], command_id())
        self.assertFalse(Reservation.objects.filter(inquiry=inquiry).exists())

    def test_endpoint_amendment_invalidates_offer_but_preserves_historical_quote_and_hold(self):
        inquiry, _ = self.customer(origin="Mumbai", destination="Dubai")
        original = self.offer(inquiry, "C3")
        message = service.receive_message(self.run, inquiry.chat_id, "Instead ship Shanghai to Hamburg.", command_id())["entityId"]
        service.update_requirements(self.run, inquiry.id, [message], {"origin": "Shanghai", "destination": "Hamburg"}, "Amended endpoints.")
        self.assert_domain_error("stale_proposal", service.send_quote, self.run, inquiry.id, "C3", command_id())
        self.assertEqual([item["containerId"] for item in service.ensure_estimates(self.run, inquiry.id)], ["C4"])
        quote = self.offer(inquiry, "C4")
        hold = self.hold(inquiry, quote)
        message = service.receive_message(self.run, inquiry.chat_id, "Origin is now Mumbai.", command_id())["entityId"]
        service.update_requirements(self.run, inquiry.id, [message], {"origin": "Mumbai"}, "New request cannot revoke an existing hold.")
        context = service.get_agent_context(self.run, inquiry.id)
        self.assertEqual({item["id"] for item in context["quotes"]}, {original["id"], quote["id"]})
        self.assertEqual(context["reservations"][0]["id"], hold["id"])
        self.assertEqual(Reservation.objects.get(pk=hold["id"]).status, "active")
        quote = next(item for item in service.snapshot()["quotes"] if item["id"] == quote["id"])
        self.assertEqual((quote["origin"], quote["destination"]), ("Shanghai", "Hamburg"))
        self.assertEqual((Quote.objects.get(pk=original["id"]).terms["origin"], Quote.objects.get(pk=original["id"]).terms["destination"]), ("Mumbai", "Dubai"))

    def test_sparse_null_endpoint_patch_and_removed_route_boundary(self):
        inquiry, _ = self.customer(origin="Mumbai", destination="Dubai")
        message = service.receive_message(self.run, inquiry.chat_id, "Destination undecided.", command_id())["entityId"]
        self.assert_domain_error("invalid_input", service.update_requirements, self.run, inquiry.id, [message], {"route": "R1"}, "Obsolete patch")
        self.assert_domain_error("invalid_input", service.update_requirements, self.run, inquiry.id, [message], {"destination": "   "}, "Empty patch")
        service.update_requirements(self.run, inquiry.id, [message], {"destination": None}, "Ask for destination.")
        saved = Inquiry.objects.get(pk=inquiry.id)
        self.assertEqual(saved.origin, "Mumbai")
        self.assertEqual(saved.destination, "")
        self.assertEqual(saved.volume, Decimal("4"))
        self.assertEqual(service.ensure_estimates(self.run, inquiry.id), [])
        self.assertIsNone(service.get_agent_context(self.run, inquiry.id)["requirements"]["destination"])


@skipUnless(connection.vendor == "postgresql", "Row-lock race requires PostgreSQL.")
class CapacityRaceTests(DomainHelpers, TransactionTestCase):
    def test_parallel_feasible_permissions_cannot_skip_new_commitment_review(self):
        a, _ = self.customer("A", 3)
        b, _ = self.customer("B", 3)
        qa, qb = self.offer(a), self.offer(b)
        self.policy(allows=[a.id, b.id])
        barrier = Barrier(2)

        def attempt(inquiry_id, quote_id):
            close_old_connections()
            try:
                barrier.wait(timeout=10)
                try:
                    return service.reserve_space(self.run, inquiry_id, quote_id, command_id())["id"]
                except DomainError as error:
                    return error.code
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(attempt, a.id, qa["id"])
            second = pool.submit(attempt, b.id, qb["id"])
            results = [first.result(timeout=20), second.result(timeout=20)]
        self.assertEqual(Reservation.objects.filter(status="active").count(), 1)
        self.assertIn("allocation_review", results)
        container = service.snapshot()["containers"][0]
        self.assertEqual((container["booked"], container["reserved"], container["available"]), (24, 3, 3))

    def test_parallel_duplicate_command_creates_exactly_one_hold_and_receipt(self):
        inquiry, _ = self.customer()
        quote = self.offer(inquiry)
        self.policy(allows=[inquiry.id])
        command = command_id()
        barrier = Barrier(2)

        def attempt():
            close_old_connections()
            try:
                barrier.wait(timeout=10)
                return service.reserve_space(self.run, inquiry.id, quote["id"], command)
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as pool:
            first, second = pool.submit(attempt), pool.submit(attempt)
            self.assertEqual(first.result(timeout=20), second.result(timeout=20))
        self.assertEqual(Reservation.objects.filter(status="active").count(), 1)
        self.assertEqual(CommandReceipt.objects.filter(run_id=self.run, command_id=command).count(), 1)


class LaneMigrationTests(DomainHelpers, TransactionTestCase):
    def test_current_world_commitments_inputs_and_quote_terms_survive_cutover(self):
        inquiry, _ = self.customer("Live user")
        quote = self.offer(inquiry)
        hold = self.hold(inquiry, quote)
        pending = service.receive_message(self.run, inquiry.chat_id, "Please keep my existing booking discussion.", command_id())["entityId"]
        before = service.get_world()
        before_bookings = set(Booking.objects.values_list("id", flat=True))
        before_messages = set(Message.objects.values_list("id", flat=True))
        original_terms = dict(Quote.objects.get(pk=quote["id"]).terms)
        executor = MigrationExecutor(connection)
        current_targets = executor.loader.graph.leaf_nodes()
        self.addCleanup(lambda: MigrationExecutor(connection).migrate(current_targets))
        legacy_target = [("freight", "0001_initial")]
        executor.migrate(legacy_target)
        legacy = executor.loader.project_state(legacy_target).apps
        LegacyInquiry = legacy.get_model("freight", "Inquiry")
        LegacyQuote = legacy.get_model("freight", "Quote")
        LegacyBooking = legacy.get_model("freight", "Booking")
        LegacyWorld = legacy.get_model("freight", "World")
        LegacyReceipt = legacy.get_model("freight", "CommandReceipt")
        LegacyInquiry.objects.update(route="R1")
        legacy_chat = legacy.get_model("freight", "Chat").objects.create(run_id=self.run, shipper="Unmapped historical inquiry")
        unknown = LegacyInquiry.objects.create(run_id=self.run, chat=legacy_chat, route="Unmapped")
        for value in LegacyQuote.objects.all():
            terms = dict(value.terms)
            terms.pop("origin")
            terms.pop("destination")
            value.terms = terms
            value.save(update_fields=["terms"])
        for value in LegacyBooking.objects.all():
            provenance = dict(value.provenance)
            provenance["terms"].pop("origin")
            provenance["terms"].pop("destination")
            value.provenance = provenance
            value.save(update_fields=["provenance"])
        for value in LegacyReceipt.objects.filter(operation="quote.send"):
            result = dict(value.result)
            result.pop("origin")
            result.pop("destination")
            result["terms"].pop("origin")
            result["terms"].pop("destination")
            value.result = result
            value.save(update_fields=["result"])
        config = dict(before.provider_config)
        profile = config.pop("demandProfiles")["R1"]
        config["demandProfile"] = {"route": "R1", **profile}
        LegacyWorld.objects.filter(pk=1).update(provider_config=config)
        legacy.get_model("freight", "ContainerDeparture").objects.filter(id__in=["C3", "C4"]).delete()
        executor = MigrationExecutor(connection)
        executor.migrate(current_targets)
        after = service.get_world()
        self.assertEqual(str(after.run_id), self.run)
        self.assertEqual(after.now, before.now)
        self.assertEqual(after.scenario_id, before.scenario_id)
        self.assertEqual(set(Booking.objects.values_list("id", flat=True)), before_bookings)
        self.assertEqual(set(Message.objects.values_list("id", flat=True)), before_messages)
        self.assertFalse(Message.objects.get(pk=pending).processed)
        self.assertEqual(Reservation.objects.get(pk=hold["id"]).status, "active")
        self.assertEqual(Quote.objects.get(pk=quote["id"]).terms, original_terms)
        self.assertEqual((Inquiry.objects.get(pk=unknown.id).origin, Inquiry.objects.get(pk=unknown.id).destination), ("", ""))
        self.assertEqual((Inquiry.objects.get(pk=inquiry.id).origin, Inquiry.objects.get(pk=inquiry.id).destination), ("Singapore", "Rotterdam"))
        for value in Booking.objects.all():
            self.assertEqual((value.provenance["terms"]["origin"], value.provenance["terms"]["destination"]), ("Singapore", "Rotterdam"))
        for value in CommandReceipt.objects.filter(operation="quote.send"):
            self.assertEqual((value.result["origin"], value.result["destination"]), ("Singapore", "Rotterdam"))
        containers = {value["id"]: value for value in service.snapshot()["containers"]}
        self.assertEqual(containers["C1"]["available"], 2)
        self.assertEqual((containers["C3"]["available"], containers["C4"]["available"]), (30, 30))
        self.assertEqual(set(after.provider_config["demandProfiles"]), {"R1", "R2", "R3"})
        self.assertTrue(after.review_required)

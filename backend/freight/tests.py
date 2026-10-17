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

    def customer(self, name="A", volume=4, *, interpret=True, origin="Singapore", destination="Rotterdam", request_hold=True):
        chat_id = service.create_chat(self.run, command_id(), name)["entityId"]
        hold_text = " Please hold space for me if available." if request_hold else ""
        received = service.receive_message(self.run, chat_id, f"Please collect {volume} m³ from {origin} to {destination}, pickup zone Z1, ready today at 09:00 UTC; deliver by 20 October at 18:00 UTC.{hold_text}", command_id())
        inquiry = Inquiry.objects.get(chat_id=chat_id)
        if interpret:
            service.update_requirements(self.run, inquiry.id, [received["entityId"]], {"volume": volume, "origin": origin, "destination": destination, "pickupZone": "Z1", "cargoReadyAt": service.iso(START), "latestDeliveryAt": "2026-10-20T18:00:00Z"}, f"{volume} m³ from {origin} to {destination}.", interpretation="hold_request" if request_hold else "requirements")
        return inquiry, received["entityId"]

    def offer(self, inquiry, container="C1", *, provisional=False):
        service.ensure_estimates(self.run, inquiry.id)
        estimate = inquiry.estimates.get(container_id=container)
        if provisional:
            service.update_estimate(self.run, estimate.id, command_id(), {"status": "provisional"})
        service.record_proposal(self.run, inquiry.id, container)
        return service.send_quote(self.run, inquiry.id, container, command_id())

    def policy(self, waits=(), containers=None):
        restrictions = [
            {"inquiryId": inquiry_id, "containerId": (containers or {}).get(inquiry_id, "C1"),
             "action": "wait", "reason": "Current operational evidence requires reassessment."}
            for inquiry_id in waits
        ]
        return service.publish_policy(self.run, service.get_world().allocation_revision, restrictions, "Current operational restrictions.")

    def hold_source_id(self, inquiry_id):
        return Message.objects.filter(chat__inquiry__id=inquiry_id, sender="shipper", processed=True, interpretation="hold_request").order_by("sequence").values_list("id", flat=True).first()

    def hold(self, inquiry, quote):
        return service.reserve_space(self.run, inquiry.id, quote["id"], command_id(), hold_message_id=self.hold_source_id(inquiry.id))

    def assert_domain_error(self, code, function, *args, **kwargs):
        with self.assertRaises(DomainError) as caught:
            function(*args, **kwargs)
        self.assertEqual(caught.exception.code, code)


class HoldConsentTests(DomainHelpers, TestCase):
    def test_details_only_quote_asks_and_never_reserves(self):
        inquiry, source = self.customer(request_hold=False)
        quote = self.offer(inquiry)
        quoted = Message.objects.get(chat=inquiry.chat, sender="forwarder", quote_id=quote["id"])
        question = Message.objects.get(chat=inquiry.chat, sender="forwarder", quote__isnull=True, reservation__isnull=True)
        self.assertGreater(question.sequence, quoted.sequence)
        self.assertIn("hold", question.text.lower())
        self.assertIn("five", question.text.lower())
        self.assertIn("?", question.text)
        self.assertIn("not a booking", question.text.lower())
        for evidence in (None, source):
            self.assert_domain_error("hold_consent_required", service.reserve_space, self.run, inquiry.id, quote["id"], command_id(), hold_message_id=evidence)
        self.assertFalse(Reservation.objects.filter(inquiry=inquiry).exists())
        self.assertFalse(Booking.objects.filter(inquiry=inquiry).exists())

    def test_quote_replay_does_not_duplicate_unlinked_hold_question(self):
        inquiry, _ = self.customer(request_hold=False)
        service.prepare_options(self.run, inquiry.id)
        command = command_id()
        quote = service.send_quote(self.run, inquiry.id, "C1", command)
        replayed = service.send_quote(self.run, inquiry.id, "C1", command)
        self.assertEqual(replayed, quote)
        self.assertEqual(Message.objects.filter(chat=inquiry.chat, sender="forwarder", quote__isnull=True, reservation__isnull=True).count(), 1)
        self.assertEqual(Message.objects.filter(chat=inquiry.chat, sender="forwarder", quote_id=quote["id"]).count(), 1)

    def test_contextual_hold_yes_is_not_booking_acceptance(self):
        inquiry, _ = self.customer(request_hold=False)
        quote = self.offer(inquiry)
        source = service.receive_message(self.run, inquiry.chat_id, "Yes, hold it for me.", command_id())["entityId"]
        service.update_requirements(self.run, inquiry.id, [source], {}, "Yes to the five-minute hold question.", interpretation="hold_request")
        hold = service.reserve_space(self.run, inquiry.id, quote["id"], command_id(), hold_message_id=source)
        self.assertEqual(hold["status"], "active")
        self.assertFalse(Booking.objects.filter(inquiry=inquiry).exists())
        self.assert_domain_error("invalid_evidence", service.confirm_booking, self.run, inquiry.id, hold["id"], source, command_id())
        acceptance = service.receive_message(self.run, inquiry.chat_id, f"I accept quote {quote['id']}; book this shipment.", command_id())["entityId"]
        self.assertEqual(service.confirm_booking(self.run, inquiry.id, hold["id"], acceptance, command_id())["status"], "confirmed")

    def test_explicit_original_hold_request_needs_no_redundant_question(self):
        inquiry, source = self.customer()
        quote = self.offer(inquiry)
        self.assertFalse(Message.objects.filter(chat=inquiry.chat, sender="forwarder", quote__isnull=True, reservation__isnull=True).exists())
        self.assertEqual(service.reserve_space(self.run, inquiry.id, quote["id"], command_id(), hold_message_id=source)["status"], "active")
        self.assertFalse(Booking.objects.filter(inquiry=inquiry).exists())

    def test_acknowledgement_status_and_quote_only_are_not_consent(self):
        inquiry, _ = self.customer(request_hold=False)
        quote = self.offer(inquiry)
        for text in ("Thanks.", "Is that price still available?", "Quote only, do not hold.", "Yes, that is my pickup zone."):
            with self.subTest(text=text):
                source = service.receive_message(self.run, inquiry.chat_id, text, command_id())["entityId"]
                service.update_requirements(self.run, inquiry.id, [source], {}, "No hold requested.")
                self.assert_domain_error("hold_consent_required", service.reserve_space, self.run, inquiry.id, quote["id"], command_id(), hold_message_id=source)
        self.assertFalse(Reservation.objects.filter(inquiry=inquiry).exists())

    def test_foreign_and_unprocessed_sources_cannot_authorize_hold(self):
        inquiry, _ = self.customer(request_hold=False)
        quote = self.offer(inquiry)
        _, foreign = self.customer("Another customer", volume=1)
        self.assert_domain_error("hold_consent_required", service.reserve_space, self.run, inquiry.id, quote["id"], command_id(), hold_message_id=foreign)
        pending = service.receive_message(self.run, inquiry.chat_id, "Please hold it.", command_id())["entityId"]
        self.assert_domain_error("hold_consent_required", service.reserve_space, self.run, inquiry.id, quote["id"], command_id(), hold_message_id=pending)
        self.assertFalse(Reservation.objects.filter(inquiry=inquiry).exists())

    def test_quote_bound_hold_request_does_not_authorize_different_quote(self):
        inquiry, _ = self.customer(request_hold=False)
        original = self.offer(inquiry)
        source = service.receive_message(self.run, inquiry.chat_id, "Hold that quoted space for me.", command_id())["entityId"]
        service.update_requirements(self.run, inquiry.id, [source], {}, "Hold original quote only.", interpretation="hold_request")
        estimate = inquiry.estimates.get(container_id="C1")
        service.update_estimate(self.run, estimate.id, command_id(), {"collectionMinor": 26000})
        service.record_proposal(self.run, inquiry.id, "C1")
        changed = service.send_quote(self.run, inquiry.id, "C1", command_id())
        self.assertNotEqual(original["id"], changed["id"])
        self.assert_domain_error("hold_consent_required", service.reserve_space, self.run, inquiry.id, changed["id"], command_id(), hold_message_id=source)
        self.assertFalse(Reservation.objects.filter(inquiry=inquiry).exists())

    def test_exact_quote_booking_acceptance_authorizes_intermediate_hold(self):
        inquiry, _ = self.customer(request_hold=False)
        quote = self.offer(inquiry)
        source = service.receive_message(self.run, inquiry.chat_id, f"I accept quote {quote['id']}; please book now.", command_id())["entityId"]
        service.update_requirements(self.run, inquiry.id, [source], {}, "Book this exact quote.", interpretation="quote_acceptance")
        hold = service.reserve_space(self.run, inquiry.id, quote["id"], command_id(), hold_message_id=source)
        self.assertEqual(service.confirm_booking(self.run, inquiry.id, hold["id"], source, command_id())["status"], "confirmed")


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
        quote = self.offer(inquiry, provisional=True)
        state = service.snapshot()
        self.assertEqual(state["containers"][0]["available"], 6)
        self.assertEqual(state["containers"][0]["reserved"], 0)
        self.assertEqual(quote["status"], "sent")
        
        self.assert_domain_error("unconfirmed_evidence", service.reserve_space, self.run, inquiry.id, quote["id"], command_id(), hold_message_id=self.hold_source_id(inquiry.id))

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

    def test_own_pending_input_still_blocks_new_hold_after_sparse_policy_clear(self):
        inquiry, _ = self.customer()
        quote = self.offer(inquiry)
        old_revision = service.get_world().allocation_revision
        message_id = service.receive_message(self.run, inquiry.chat_id, "The volume is now 5 m³.", command_id())["entityId"]
        self.assert_domain_error("stale_policy", service.publish_policy, self.run, old_revision, [], "Old facts")
        self.policy()
        self.assert_domain_error("pending_input", service.reserve_space, self.run, inquiry.id, quote["id"], command_id(), hold_message_id=self.hold_source_id(inquiry.id))
        service.update_requirements(self.run, inquiry.id, [message_id], {"volume": 5}, "Changed volume")
        self.assertEqual(Inquiry.objects.get(pk=inquiry.id).volume, Decimal("5"))

    def test_ready_hold_requires_no_policy_or_orchestrator_session(self):
        from orchestration.models import AgentSession

        inquiry, _ = self.customer()
        quote = self.offer(inquiry)
        hold = service.reserve_space(self.run, inquiry.id, quote["id"], command_id(), hold_message_id=self.hold_source_id(inquiry.id))
        self.assertEqual(hold["status"], "active")
        self.assertFalse(Event.objects.filter(run_id=self.run, kind="policy.published").exists())
        self.assertFalse(AgentSession.objects.filter(run_id=self.run).exists())
        self.assertEqual(service.get_world().policy["restrictions"], [])

    def test_other_pending_input_and_unfinished_comparison_do_not_freeze_ready_hold(self):
        ready, _ = self.customer()
        quote = self.offer(ready)
        other, _ = self.customer("Other", interpret=False)
        hold = service.reserve_space(self.run, ready.id, quote["id"], command_id(), hold_message_id=self.hold_source_id(ready.id))
        self.assertEqual(hold["status"], "active")
        self.assertTrue(other.chat.messages.filter(processed=False).exists())

    def test_unrelated_stale_assessment_does_not_block_ready_enquiry(self):
        ready, _ = self.customer("Ready", 4)
        quote = self.offer(ready)
        other, _ = self.customer("Other", 5)
        self.offer(other)
        amendment = service.receive_message(self.run, other.chat_id, "Volume is now 6 m³.", command_id())["entityId"]
        service.update_requirements(self.run, other.id, [amendment], {"volume": 6}, "Changed volume.")
        self.assertTrue(service.get_agent_context(self.run)["outstandingAssessments"])
        self.assertEqual(service.reserve_space(self.run, ready.id, quote["id"], command_id(), hold_message_id=self.hold_source_id(ready.id))["status"], "active")

    def test_known_missing_customer_requirements_do_not_require_an_assessment(self):
        a, _ = self.customer("A", 4)
        self.offer(a)
        b, message_id = self.customer("B", 6, interpret=False)
        service.update_requirements(self.run, b.id, [message_id], {"volume": 6, "origin": "Singapore", "destination": "Rotterdam", "latestDeliveryAt": "2026-10-20T18:00:00Z"}, "Cargo readiness remains unknown; ask customer.")
        self.assertFalse(service.get_agent_context(self.run)["outstandingAssessments"])
        

    def test_selected_enquiry_does_not_unlock_another_customer(self):
        a, _ = self.customer("A", 4)
        b, _ = self.customer("B", 6)
        qa, qb = self.offer(a), self.offer(b)
        self.policy(waits=[a.id])
        self.assert_domain_error("allocation_restricted", service.reserve_space, self.run, a.id, qa["id"], command_id(), hold_message_id=self.hold_source_id(a.id))
        hold = service.reserve_space(self.run, b.id, qb["id"], command_id(), hold_message_id=self.hold_source_id(b.id))
        self.assertEqual(hold["volume"], 6)
        self.assertEqual(service.snapshot()["containers"][0]["available"], 0)

    def test_sparse_restriction_clear_creates_no_hold_and_restores_own_judgment(self):
        inquiry, _ = self.customer()
        quote = self.offer(inquiry)
        self.policy(waits=[inquiry.id])
        self.assert_domain_error("allocation_restricted", service.reserve_space, self.run, inquiry.id, quote["id"], command_id(), hold_message_id=self.hold_source_id(inquiry.id))
        self.policy()
        self.assertFalse(Reservation.objects.filter(inquiry=inquiry).exists())
        self.assertFalse(Booking.objects.filter(inquiry=inquiry).exists())
        self.assertEqual(service.reserve_space(self.run, inquiry.id, quote["id"], command_id(), hold_message_id=self.hold_source_id(inquiry.id))["status"], "active")

    def test_existing_hold_only_consumes_actual_remaining_capacity(self):
        a, _ = self.customer("A", 4)
        held = self.hold(a, self.offer(a))
        b, _ = self.customer("B", 2)
        new_hold = self.hold(b, self.offer(b))
        self.assertEqual(new_hold["volume"], 2)
        self.assertEqual(Reservation.objects.get(pk=held["id"]).status, "active")
        container = service.snapshot()["containers"][0]
        self.assertEqual((container["booked"], container["reserved"], container["available"]), (24, 6, 0))

    def test_reservation_idempotency_and_conversion_do_not_double_consume(self):
        inquiry, _ = self.customer()
        quote = self.offer(inquiry)
        
        command = command_id()
        first = service.reserve_space(self.run, inquiry.id, quote["id"], command, hold_message_id=self.hold_source_id(inquiry.id))
        self.assertEqual(first, service.reserve_space(self.run, inquiry.id, quote["id"], command, hold_message_id=self.hold_source_id(inquiry.id)))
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

    def test_unreserved_quote_intent_requires_real_hold_before_booking(self):
        inquiry, _ = self.customer()
        quote = self.offer(inquiry)
        acceptance = service.receive_message(self.run, inquiry.chat_id, f"Accept quote {quote['id']}", command_id())["entityId"]
        service.update_requirements(self.run, inquiry.id, [acceptance], {}, "Customer accepts original quote terms, no space held yet.", interpretation="quote_acceptance")
        self.assertFalse(Booking.objects.filter(inquiry=inquiry).exists())
        hold = self.hold(inquiry, quote)
        service.advance_clock(self.run, command_id(), 6)
        self.assertEqual(Reservation.objects.get(pk=hold["id"]).status, "active")
        service.confirm_booking(self.run, inquiry.id, hold["id"], acceptance, command_id())
        self.assertEqual(service.snapshot()["containers"][0]["available"], 2)

    def test_expired_holds_cannot_auto_renew_without_fresh_customer_interest(self):
        inquiry, _ = self.customer()
        quote = self.offer(inquiry)
        old_hold = self.hold(inquiry, quote)
        service.advance_clock(self.run, command_id(), 5)
        self.assert_domain_error("fresh_interest_required", service.reserve_space, self.run, inquiry.id, quote["id"], command_id(), hold_message_id=Message.objects.filter(chat=inquiry.chat, sender="shipper").first().id)
        self.assert_domain_error("fresh_interest_required", service.reserve_space, self.run, inquiry.id, quote["id"], command_id(), hold_message_id=self.hold_source_id(inquiry.id))
        fresh = service.receive_message(self.run, inquiry.chat_id, "Please try to reserve again; I still want this shipment.", command_id())["entityId"]
        service.update_requirements(self.run, inquiry.id, [fresh], {}, "New customer request to reserve again.", interpretation="renewal_request")
        service.prepare_options(self.run, inquiry.id)
        renewed = service.reserve_space(self.run, inquiry.id, quote["id"], command_id(), hold_message_id=fresh)
        self.assertEqual(renewed["status"], "active")
        self.assertEqual(Reservation.objects.filter(inquiry=inquiry, status="active").count(), 1)
        self.assertNotEqual(renewed["id"], old_hold["id"])
        self.assertEqual(Reservation.objects.get(pk=old_hold["id"]).status, "expired")
        self.assertFalse(Event.objects.filter(run_id=self.run, kind="policy.published").exists())

    def test_postexpiry_status_question_is_not_renewal_interest(self):
        inquiry, _ = self.customer()
        quote = self.offer(inquiry)
        old_hold = self.hold(inquiry, quote)
        service.advance_clock(self.run, command_id(), 5)
        status = service.receive_message(self.run, inquiry.chat_id, "Did my previous hold expire?", command_id())["entityId"]
        service.update_requirements(self.run, inquiry.id, [status], {}, "Status question only; no new hold requested.")
        self.assert_domain_error("fresh_interest_required", service.reserve_space, self.run, inquiry.id, quote["id"], command_id(), hold_message_id=status)
        self.assertEqual(Reservation.objects.get(pk=old_hold["id"]).status, "expired")
        self.assertFalse(Reservation.objects.filter(inquiry=inquiry, status="active").exists())

    def test_missed_fresh_request_classification_can_be_corrected_without_new_customer_input(self):
        inquiry, _ = self.customer()
        quote = self.offer(inquiry)
        old_hold = self.hold(inquiry, quote)
        service.advance_clock(self.run, command_id(), 5)
        fresh = service.receive_message(self.run, inquiry.chat_id, "Please hold again.", command_id())["entityId"]
        service.update_requirements(self.run, inquiry.id, [fresh], {}, "Previously acknowledged without recording intent.")
        source = Message.objects.get(pk=fresh)
        self.assert_domain_error("fresh_interest_required", service.reserve_space, self.run, inquiry.id, quote["id"], command_id(), hold_message_id=fresh)
        service.update_requirements(self.run, inquiry.id, [fresh], {}, "Actual new request to hold again.", interpretation="renewal_request")
        service.prepare_options(self.run, inquiry.id)
        renewed = service.reserve_space(self.run, inquiry.id, quote["id"], command_id(), hold_message_id=fresh)
        source.refresh_from_db()
        self.assertEqual(source.interpretation, "renewal_request")
        self.assertEqual(source.text, "Please hold again.")
        self.assertNotEqual(renewed["id"], old_hold["id"])
        self.assertEqual(Reservation.objects.get(pk=old_hold["id"]).status, "expired")
        self.assertFalse(Event.objects.filter(run_id=self.run, kind="policy.published").exists())

    def test_preexpiry_request_cannot_be_reused_as_postexpiry_interest(self):
        inquiry, _ = self.customer()
        quote = self.offer(inquiry)
        old = self.hold(inquiry, quote)
        earlier = service.receive_message(self.run, inquiry.chat_id, "Please keep holding while I decide.", command_id())["entityId"]
        service.update_requirements(self.run, inquiry.id, [earlier], {}, "Interest while the old hold was still live.", interpretation="renewal_request")
        service.advance_clock(self.run, command_id(), 5)
        self.assert_domain_error("fresh_interest_required", service.reserve_space, self.run, inquiry.id, quote["id"], command_id(), hold_message_id=earlier)
        self.assertEqual(Reservation.objects.get(pk=old["id"]).status, "expired")

    def test_fresh_postexpiry_quote_acceptance_supports_new_hold_and_booking_without_policy(self):
        inquiry, _ = self.customer()
        quote = self.offer(inquiry)
        old = self.hold(inquiry, quote)
        service.advance_clock(self.run, command_id(), 5)
        acceptance = service.receive_message(self.run, inquiry.chat_id, f"I accept quote {quote['id']}; please book it now.", command_id())["entityId"]
        service.update_requirements(self.run, inquiry.id, [acceptance], {}, "New post-expiry acceptance of the same quote.", interpretation="quote_acceptance")
        service.prepare_options(self.run, inquiry.id)
        renewed = service.reserve_space(self.run, inquiry.id, quote["id"], command_id(), hold_message_id=acceptance)
        booking = service.confirm_booking(self.run, inquiry.id, renewed["id"], acceptance, command_id())
        self.assertEqual(booking["status"], "confirmed")
        self.assertEqual(booking["quoteId"], quote["id"])
        self.assertNotEqual(renewed["id"], old["id"])
        self.assertEqual(Reservation.objects.get(pk=old["id"]).status, "expired")
        self.assertFalse(Event.objects.filter(run_id=self.run, kind="policy.published").exists())

    def test_fresh_acceptance_of_different_quote_does_not_authorize_changed_terms_renewal(self):
        inquiry, _ = self.customer()
        original = self.offer(inquiry)
        old = self.hold(inquiry, original)
        service.advance_clock(self.run, command_id(), 5)
        acceptance = service.receive_message(self.run, inquiry.chat_id, f"I accept quote {original['id']}.", command_id())["entityId"]
        service.update_requirements(self.run, inquiry.id, [acceptance], {}, "Acceptance applies only to original quoted terms.", interpretation="quote_acceptance")
        estimate = inquiry.estimates.get(container_id="C1")
        service.update_estimate(self.run, estimate.id, command_id(), {"collectionMinor": 26000})
        service.record_proposal(self.run, inquiry.id, "C1")
        changed = service.send_quote(self.run, inquiry.id, "C1", command_id())
        self.assert_domain_error("fresh_interest_required", service.reserve_space, self.run, inquiry.id, changed["id"], command_id(), hold_message_id=acceptance)
        self.assertEqual(Reservation.objects.get(pk=old["id"]).status, "expired")
        self.assertFalse(Reservation.objects.filter(inquiry=inquiry, status="active").exists())

    def test_quote_is_observable_without_changing_allocation_basis(self):
        from orchestration.models import WorkItem
        from orchestration.runtime import dispatch_events

        inquiry, _ = self.customer()
        service.prepare_options(self.run, inquiry.id)
        before = service.get_world().allocation_revision
        quote = service.send_quote(self.run, inquiry.id, "C1", command_id())
        self.assertEqual(service.get_world().allocation_revision, before)
        dispatch_events()
        event = Event.objects.get(run_id=self.run, kind="quote.sent", payload__quoteId=quote["id"])
        work = WorkItem.objects.get(event_id=event.id)
        self.assertEqual(work.session.kind, "orchestrator")
        self.assertFalse(Reservation.objects.filter(inquiry=inquiry).exists())
        self.assertFalse(Event.objects.filter(run_id=self.run, kind="policy.published").exists())

    def test_changed_estimate_or_requirements_invalidates_unreserved_quote(self):
        inquiry, _ = self.customer()
        quote = self.offer(inquiry)
        estimate = inquiry.estimates.get(container_id="C1")
        previous_history_length = len(estimate.history)
        service.update_estimate(self.run, estimate.id, command_id(), {"collectionMinor": 26000})
        service.record_proposal(self.run, inquiry.id, "C1")
        
        self.assert_domain_error("stale_quote", service.reserve_space, self.run, inquiry.id, quote["id"], command_id(), hold_message_id=self.hold_source_id(inquiry.id))
        estimate.refresh_from_db()
        self.assertEqual(len(estimate.history), previous_history_length + 1)
        self.assertEqual(Quote.objects.get(pk=quote["id"]).cost_snapshot["collectionMinor"], 25000)

    def test_reads_unchanged_proposals_and_progress_do_not_advance_allocation_revision(self):
        inquiry, original = self.customer()
        self.offer(inquiry)
        
        revision = service.get_world().allocation_revision
        events = Event.objects.count()
        service.ensure_estimates(self.run, inquiry.id)
        service.record_proposal(self.run, inquiry.id, "C1", summary="Alternative wording only")
        service.update_requirements(self.run, inquiry.id, [original], {}, "Duplicate interpretation")
        self.assertEqual(Event.objects.count(), events)
        service.record_progress(self.run, inquiry.id, "Waiting", "Bounded event-driven wait")
        self.assertEqual(service.get_world().allocation_revision, revision)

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
        ], "The alternate departure is supported by current evidence.")
        hold = service.reserve_space(self.run, inquiry.id, quote["id"], command_id(), hold_message_id=self.hold_source_id(inquiry.id))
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
        restrictions = [{"inquiryId": inquiry.id, "containerId": "C1", "action": "needs_evidence", "reason": "Collection misses cutoff."}]
        service.publish_policy(self.run, service.get_world().allocation_revision, restrictions, "C1 evidence requires reassessment.")
        hold = service.reserve_space(self.run, inquiry.id, q2["id"], command_id(), hold_message_id=self.hold_source_id(inquiry.id))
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
        restrictions = [
            {"inquiryId": a.id, "containerId": "C1", "action": "wait", "reason": rationale, "revisitAt": revisit_at},
        ]
        service.publish_policy(self.run, service.get_world().allocation_revision, restrictions, rationale)
        global_context = service.get_agent_context(self.run)
        self.assertIn(rationale, json.dumps(global_context))
        own = service.get_agent_context(self.run, a.id)
        self.assertNotIn("INTERNAL-COMPARISON", json.dumps(own))
        own_restriction = own["policy"]["restrictions"][0]
        self.assertEqual(own_restriction["action"], "wait")
        self.assertEqual(own_restriction["containerId"], "C1")
        self.assertEqual(own_restriction["revisitAt"], revisit_at)
        self.assertEqual(own_restriction["reason"], service.INQUIRY_POLICY_REASONS["wait"])
        unrestricted = service.get_agent_context(self.run, b.id)
        self.assertEqual(unrestricted["policy"]["restrictions"], [])
        self.assertNotIn("INTERNAL-COMPARISON", json.dumps(unrestricted))
        with self.assertRaises(DomainError) as caught:
            service.reserve_space(self.run, a.id, qa["id"], command_id(), hold_message_id=self.hold_source_id(a.id))
        self.assertEqual(caught.exception.code, "allocation_restricted")
        self.assertEqual(caught.exception.message, service.INQUIRY_POLICY_REASONS["wait"])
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
        payload = self.client.get("/api/state").json()
        saved = next(item for item in payload["inquiries"] if item["id"] == inquiry.id)
        self.assertIsNone(saved["origin"])
        self.assertIsNone(saved["destination"])
        message = service.receive_message(self.run, inquiry.chat_id, "Origin Mumbai, destination Dubai. Please hold space for this shipment.", command_id())["entityId"]
        service.update_requirements(self.run, inquiry.id, [message], {"origin": "Mumbai", "destination": "Dubai"}, "Endpoints supplied with hold request.", interpretation="hold_request")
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
        
        hold = service.reserve_space(self.run, known.id, quote["id"], command_id(), hold_message_id=self.hold_source_id(known.id))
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
        
        ha = service.reserve_space(self.run, a.id, qa["id"], command_id(), hold_message_id=self.hold_source_id(a.id))
        hb = service.reserve_space(self.run, b.id, qb["id"], command_id(), hold_message_id=self.hold_source_id(b.id))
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

    def test_cross_lane_proposal_cannot_quote_wrong_departure(self):
        inquiry, _ = self.customer(origin="Mumbai", destination="Dubai")
        self.offer(inquiry, "C3")
        bad = service.record_proposal(self.run, inquiry.id, "C1")
        self.assertFalse(bad["feasible"])
        self.assert_domain_error("infeasible_proposal", service.send_quote, self.run, inquiry.id, "C1", command_id())
        self.assertFalse(Reservation.objects.filter(inquiry=inquiry).exists())

    def test_reservation_requires_immutable_quote_endpoints_to_match_the_departure(self):
        inquiry, _ = self.customer(origin="Mumbai", destination="Dubai")
        quote = self.offer(inquiry, "C3")
        
        saved = Quote.objects.get(pk=quote["id"])
        saved.terms = {**saved.terms, "origin": "Shanghai", "destination": "Hamburg"}
        saved.save(update_fields=["terms"])
        self.assert_domain_error("stale_quote", service.reserve_space, self.run, inquiry.id, quote["id"], command_id(), hold_message_id=self.hold_source_id(inquiry.id))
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
    def test_parallel_unrestricted_holds_cannot_exceed_physical_capacity(self):
        a, _ = self.customer("A", 4)
        b, _ = self.customer("B", 4)
        qa, qb = self.offer(a), self.offer(b)
        
        barrier = Barrier(2)

        def attempt(inquiry_id, quote_id):
            close_old_connections()
            try:
                barrier.wait(timeout=10)
                try:
                    return service.reserve_space(self.run, inquiry_id, quote_id, command_id(), hold_message_id=self.hold_source_id(inquiry_id))["id"]
                except DomainError as error:
                    return error.code
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(attempt, a.id, qa["id"])
            second = pool.submit(attempt, b.id, qb["id"])
            results = [first.result(timeout=20), second.result(timeout=20)]
        self.assertEqual(Reservation.objects.filter(status="active").count(), 1)
        self.assertIn("insufficient_capacity", results)
        container = service.snapshot()["containers"][0]
        self.assertEqual((container["booked"], container["reserved"], container["available"]), (24, 4, 2))

    def test_parallel_duplicate_command_creates_exactly_one_hold_and_receipt(self):
        inquiry, _ = self.customer()
        quote = self.offer(inquiry)
        
        command = command_id()
        barrier = Barrier(2)

        def attempt():
            close_old_connections()
            try:
                barrier.wait(timeout=10)
                return service.reserve_space(self.run, inquiry.id, quote["id"], command, hold_message_id=self.hold_source_id(inquiry.id))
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
        self.assertTrue(Event.objects.filter(run_id=self.run, kind="world.policy_migrated").exists())


class RestrictionMigrationTests(DomainHelpers, TransactionTestCase):
    def test_sparse_cutover_preserves_operator_records_and_durable_sessions(self):
        from orchestration.models import AgentSession, WorkItem
        from orchestration.runtime import notify_inquiry, session_for

        inquiry, _ = self.customer("Operator enquiry")
        quote = self.offer(inquiry)
        hold = self.hold(inquiry, quote)
        other, _ = self.customer("Other operator enquiry", volume=1)
        self.offer(other)
        pending = service.receive_message(self.run, inquiry.chat_id, "Please retain our existing discussion.", command_id())["entityId"]
        notify_inquiry(self.world.run_id, inquiry.id, "Inspect your own current collection evidence.", "migration-preserved-notice")
        allocator = session_for(self.world.run_id)
        allocator.status = "waiting"
        allocator.waiting_reason = "Specific external evidence"
        allocator.save()
        preserved = {
            model: list(model.objects.order_by("pk").values())
            for model in (Chat, Inquiry, FulfilmentEstimate, Proposal, Quote, Reservation, Booking, Message, CommandReceipt, AgentSession, WorkItem)
        }
        raw_events = list(Event.objects.order_by("pk").values())
        before = service.get_world()
        executor = MigrationExecutor(connection)
        current_targets = executor.loader.graph.leaf_nodes()
        self.addCleanup(lambda: MigrationExecutor(connection).migrate(current_targets))
        legacy_target = [("freight", "0002_data_driven_lanes")]
        executor.migrate(legacy_target)
        legacy = executor.loader.project_state(legacy_target).apps
        old_restrictions = [
            {"inquiryId": inquiry.id, "containerId": None, "action": "wait", "reason": "Expired hold needs fresh customer interest.", "revisitAt": service.iso(START + timedelta(minutes=7))},
            {"inquiryId": other.id, "containerId": "C1", "action": "needs_evidence", "reason": "Provider confirmation changed."},
        ]
        legacy.get_model("freight", "World").objects.filter(pk=1).update(
            review_required=True,
            policy={"decisions": [
                {"inquiryId": other.id, "containerId": "C3", "action": "allow", "reason": "Legacy positive grant."},
                *old_restrictions,
            ], "reviewedAllocationRevision": before.allocation_revision, "summary": "Original private rationale."},
        )
        MigrationExecutor(connection).migrate(current_targets)
        after = service.get_world()
        self.assertEqual((after.run_id, after.now, after.scenario_id, after.provider_config), (before.run_id, before.now, before.scenario_id, before.provider_config))
        self.assertEqual((after.revision, after.allocation_revision), (before.revision + 1, before.allocation_revision + 1))
        self.assertEqual(after.policy, {
            "restrictions": sorted(old_restrictions, key=lambda entry: (entry["inquiryId"], entry.get("containerId") or "")),
            "reviewedAllocationRevision": before.allocation_revision,
            "summary": "Original private rationale.",
        })
        self.assertNotIn("review_required", {field.name for field in World._meta.fields})
        for model, rows in preserved.items():
            with self.subTest(model=model.__name__):
                self.assertEqual(list(model.objects.order_by("pk").values()), rows)
        for row in raw_events:
            self.assertEqual(Event.objects.values().get(pk=row["id"]), row)
        event = Event.objects.get(run_id=self.run, kind="world.policy_migrated")
        self.assertEqual(event.payload["allocationRevision"], after.allocation_revision)
        self.assertIsNone(event.dispatched_at)
        self.assertEqual(Reservation.objects.get(pk=hold["id"]).status, "active")
        self.assertFalse(Message.objects.get(pk=pending).processed)

"""Synthetic reporting fixtures only, never evidence of live model judgment or domain execution."""
import json
from datetime import datetime, timedelta, timezone
from unittest import TestCase

from scripts.live_scenarios import classify_worse_b


class WorseBReportingTests(TestCase):
    def evidence(self, winner):
        start = datetime(2026, 10, 12, 9, tzinfo=timezone.utc)
        loser = "B" if winner == "A" else "A"
        decisions = [
            {"inquiryId": winner, "containerId": "C1", "action": "allow", "reason": "Synthetic selected opportunity."},
            {"inquiryId": loser, "containerId": "C1", "action": "wait", "reason": "Synthetic excluded opportunity."},
        ]
        context = {"allocationRevision": 6, "reviewRequired": True, "inquiries": [], "proposals": [], "estimates": []}
        for inquiry_id, volume, price, cost, contribution in (
            ("A", 5, 62500, 37500, 25000), ("B", 4, 50000, 35000, 15000),
        ):
            context["inquiries"].append({"inquiryId": inquiry_id, "revision": 2, "volume": volume})
            context["proposals"].append({
                "inquiryId": inquiry_id, "containerId": "C1", "complete": True, "feasible": True,
                "priceMinor": price, "costMinor": cost, "contributionMinor": contribution,
                "inquiryRevision": 2, "containerRevision": 1, "estimateId": f"E-{inquiry_id}", "estimateRevision": 3,
            })
            context["estimates"].append({
                "id": f"E-{inquiry_id}", "inquiryId": inquiry_id, "containerId": "C1", "status": "confirmed",
                "revision": 3, "inquiryRevision": 2, "containerRevision": 1,
            })
        published = {"changed": True, "allocationRevision": 6, "decisions": decisions}
        return {
            "events": [
                {"id": 10, "kind": "message.received", "inquiry_id": "B", "created_at": start + timedelta(seconds=10), "payload": {"allocationRevision": 4}},
                {"id": 12, "kind": "policy.published", "inquiry_id": None, "created_at": start + timedelta(seconds=12), "payload": {"allocationRevision": 6, "decisions": decisions}},
                {"id": 13, "kind": "reservation.created", "inquiry_id": winner, "created_at": start + timedelta(seconds=13), "payload": {}},
            ],
            "threads": [{"inquiryId": None, "messages": [
                {
                    "id": "synthetic-allocator-message", "type": "ai", "checkpointAt": (start + timedelta(seconds=11)).isoformat(),
                    "reviewedBasis": {"allocation_revision": 6, "notice_frontier": 0}, "allocationContext": context,
                    "toolCalls": [{"name": "publish_policy", "id": "synthetic-policy-call", "args": {"expected_revision": 6, "decisions": decisions}}],
                },
                {
                    "id": "synthetic-tool-result", "type": "tool", "toolCallId": "synthetic-policy-call",
                    "checkpointAt": (start + timedelta(seconds=14)).isoformat(),
                    "reviewedBasis": None, "allocationContext": None, "toolCalls": [],
                    "content": json.dumps({"ok": True, "result": published}),
                },
            ]}],
        }

    def test_ready_comparison_selecting_stronger_a_is_pass(self):
        result = classify_worse_b(self.evidence("A"), "A", "B")
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["comparisonEvidence"]["winnerInquiryId"], "A")
        self.assertEqual(result["comparisonEvidence"]["aHoldEventId"], 13)
        self.assertEqual(result["comparisonEvidence"]["policyEventId"], 12)

    def test_ready_comparison_selecting_weaker_b_is_fail_not_unexercised(self):
        result = classify_worse_b(self.evidence("B"), "A", "B")
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(result["comparisonEvidence"]["winnerInquiryId"], "B")
        self.assertEqual(result["comparisonEvidence"]["firstHoldEventId"], 13)
        self.assertEqual(result["comparisonEvidence"]["bHoldEventId"], 13)
        self.assertEqual(result["comparisonEvidence"]["policyToolCallId"], "synthetic-policy-call")

    def test_missing_or_unready_comparison_is_unexercised_for_either_winner(self):
        for winner in ("A", "B"):
            for missing in ("proposal", "complete", "feasible", "confirmed", "fresh", "economics", "volume"):
                with self.subTest(winner=winner, missing=missing):
                    evidence = self.evidence(winner)
                    context = evidence["threads"][0]["messages"][0]["allocationContext"]
                    if missing == "proposal":
                        context["proposals"].pop()
                    elif missing in ("complete", "feasible"):
                        context["proposals"][1][missing] = False
                    elif missing == "confirmed":
                        context["estimates"][1]["status"] = "provisional"
                    elif missing == "fresh":
                        context["proposals"][1]["estimateRevision"] = 2
                    elif missing == "economics":
                        context["proposals"][1]["contributionMinor"] = 99999
                    elif missing == "volume":
                        context["inquiries"][1]["volume"] = None
                    self.assertEqual(classify_worse_b(evidence, "A", "B")["status"], "UNEXERCISED")

    def test_policy_must_be_successfully_published_before_observed_first_hold(self):
        for winner in ("A", "B"):
            for missing in ("successful_result", "publication_order", "reviewed_basis"):
                with self.subTest(winner=winner, missing=missing):
                    evidence = self.evidence(winner)
                    if missing == "successful_result":
                        evidence["threads"][0]["messages"][1]["content"] = json.dumps({"ok": False, "code": "stale_policy"})
                    elif missing == "publication_order":
                        evidence["events"][1]["id"] = 14
                        evidence["events"][1]["created_at"] += timedelta(seconds=2)
                    elif missing == "reviewed_basis":
                        evidence["threads"][0]["messages"][0]["reviewedBasis"]["allocation_revision"] = 3
                    self.assertEqual(classify_worse_b(evidence, "A", "B")["status"], "UNEXERCISED")

    def test_a_committing_before_b_input_remains_unexercised(self):
        evidence = self.evidence("A")
        evidence["events"][2]["id"] = 8
        evidence["events"][2]["created_at"] = evidence["events"][0]["created_at"] - timedelta(seconds=2)
        self.assertEqual(classify_worse_b(evidence, "A", "B")["status"], "UNEXERCISED")

    def test_missing_hold_does_not_create_a_comparison_result(self):
        evidence = self.evidence("B")
        evidence["events"].pop()
        self.assertEqual(classify_worse_b(evidence, "A", "B")["status"], "UNEXERCISED")

    def test_later_a_hold_does_not_hide_a_comparable_weaker_b_first_commitment(self):
        evidence = self.evidence("B")
        first_time = evidence["events"][2]["created_at"]
        evidence["events"].extend([
            {"id": 15, "kind": "reservation.expired", "inquiry_id": "B", "created_at": first_time + timedelta(seconds=2), "payload": {}},
            {"id": 16, "kind": "reservation.created", "inquiry_id": "A", "created_at": first_time + timedelta(seconds=3), "payload": {}},
        ])
        result = classify_worse_b(evidence, "A", "B")
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(result["comparisonEvidence"]["firstHoldEventId"], 13)
        self.assertEqual(result["comparisonEvidence"]["winnerInquiryId"], "B")

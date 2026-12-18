import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from checker import check
from examples import examples


class CheckerTests(unittest.TestCase):
    def claim(self, policy, answer):
        claims = check(policy, answer)["claims"]
        self.assertEqual(len(claims), 1, claims)
        return claims[0]

    def test_examples(self):
        for case in examples:
            with self.subTest(case=case["name"]):
                report = check(case["policy"], case["answer"])
                self.assertEqual([c["verdict"] for c in report["claims"]], case["expected"])
                self.assertEqual([f["text"] for f in report["missing"]], case.get("missing", []))

    def test_same_rate_different_wording_then_swap_the_price(self):
        policy = "A light costs $20 per day.\n\nA stand costs $8 per day."
        for phrase in [
            "A stand costs $8 each day.", "A stand is $8 a day.", "Stands cost $8/day.",
            "It costs $8 per day to rent a stand.", "The daily rate for a stand is $8.",
            "You pay $8 per day for a stand.", "A stand costs $8.00 daily.",
        ]:
            for price, verdict in [("$8", "supported"), ("$20", "contradicted")]:
                with self.subTest(phrase=phrase, price=price):
                    claim = self.claim(policy, phrase.replace("$8", price))
                    self.assertEqual(claim["verdict"], verdict)
                    self.assertEqual(claim["evidence"], [{"line": 3, "text": "A stand costs $8 per day."}])

    def test_similarity_is_not_proof(self):
        for policy, answer in [
            ("You can cancel if the shop is closed.", "You can cancel."),
            ("Refunds take 5 business days.", "Refunds take 5 days."),
            ("Repairs may take 7 days.", "Repairs will take 7 days."),
            ("The shop pays the courier.", "The courier pays the shop."),
            ("We ship within 7 days.", "We ship within 3 days."),
            ("Delivery may take 5 days.", "Delivery may take 6 days."),
            ("A pass does not cost $6.", "A pass does not cost $8."),
            ("You can cancel if delivery is late.", "You can cancel if delivery is not late."),
            ("Pickup ends at 5 p.m. on weekdays.", "Pickup ends at 5 p.m."),
            ("For members, parking is free and delivery is free.", "Delivery is free."),
            ("You may not receive a refund.", "You cannot receive a refund."),
            ("Returns are free for members.", "Returns are free."),
            ("Delivery is free.\nMembers only.", "Delivery is free."),
            ("Delivery is free. This applies to members only.", "Delivery is free."),
            ("We pay for children.", "We pay children."),
            ("Refunds take 5 business days.", "A refund is issued in 5 calendar days."),
            ("Orders arrive within 3 business days.", "Delivery takes at most 3 days."),
            ("You do not have to return the kit.", "You must not return the kit."),
            ("You can exchange items or apply for a refund.", "You can exchange items and apply for a refund."),
            ("A pass costs $10.", "A pass costs $10 and covers all guests."),
            ("We accept returns within 14 days.", "We accept returns within 30 days."),
            ("You must return the kit within 3 days.", "You must return the kit within 10 days."),
            ("Renting a bike costs $20.", "A bike costs $20."),
        ]:
            with self.subTest(answer=answer):
                self.assertEqual(self.claim(policy, answer)["verdict"], "unsupported")

    def test_context_for_unverified_claim(self):
        policy = "A bag costs $18 per day.\nA camera costs $18 per day."
        claim = self.claim(policy, "A camera costs $18 per day with insurance included.")
        self.assertEqual(claim["verdict"], "unsupported")
        self.assertEqual(claim["evidence"][0]["line"], 2)
        self.assertIn("with insurance included", claim["reason"])
        self.assertEqual(self.claim(policy, "The ferry leaves at noon.")["evidence"], [])

    def test_model_adds_a_paraphrase_without_approving_a_channel_change(self):
        policy = "We send an email when the repair is finished."
        answer = "You'll get an email when the repair is complete."
        self.assertEqual(check(policy, answer, use_model=False)["claims"][0]["verdict"], "unsupported")
        result = self.claim(policy, answer)
        self.assertEqual((result["method"], result["verdict"]), ("model", "supported"))
        self.assertEqual(self.claim(policy, answer.replace("an email", "a text"))["verdict"], "unsupported")

    def test_roles_and_negation(self):
        rule = "Refunds are issued by the seller."
        self.assertEqual(self.claim(rule, "The seller issues refunds.")["verdict"], "supported")
        self.assertEqual(self.claim(rule, "The seller does not issue refunds.")["verdict"], "contradicted")
        rule = "All studio bookings are final and cannot be refunded."
        self.assertEqual(self.claim(rule, "Studio bookings are refundable.")["verdict"], "contradicted")

    def test_clauses_decimals_and_lists(self):
        report = check("Delivery costs $2.50. We accept cash and cards.",
                       "Delivery costs $2.50, but pickup is free. We accept cash and cards.")
        self.assertEqual([(c["text"], c["verdict"]) for c in report["claims"]], [
            ("Delivery costs $2.50", "supported"), ("pickup is free.", "unsupported"),
            ("We accept cash and cards.", "supported"),
        ])
        self.assertEqual(report["claims"][1]["evidence"], [])

    def test_money(self):
        for amount in ("$6", "$6.50", "£12.05"):
            display = amount + ("0" if "." in amount else ".00")
            self.assertEqual(self.claim("Entry costs " + amount, "Entry costs " + display)["verdict"], "supported")
        for reply in ("A tent costs $6 a day.", "A stand costs £6 a day.", "A stand costs $6 per week.",
                      "A stand costs $6.", "A stand costs $6 a day including tax."):
            self.assertEqual(self.claim("Stands are $6/day.", reply)["verdict"], "unsupported")

    def test_conflicting_evidence_in_either_order(self):
        for policy in ["Parking is free.\nParking isn't free.", "Parking isn't free.\nParking is free."]:
            claim = self.claim(policy, "Parking is free.")
            self.assertEqual(claim["verdict"], "unsupported")
            self.assertEqual(len(claim["evidence"]), 2)

    def test_missing_and_empty(self):
        policy = "- ! You must show ID.\r\n- Parking is free."
        self.assertEqual(check(policy, "You are required to show ID.")["missing"], [])
        for answer in ("", "You must not show ID."):
            self.assertEqual(check(policy, answer)["missing"], [{"line": 1, "text": "You must show ID."}])
        self.assertEqual(check("", "\n "), {"claims": [], "missing": []})
        self.assertEqual(self.claim("", "Parking is free.")["verdict"], "unsupported")

    def test_a_weaker_promise_can_omit_required_detail(self):
        policy = "! Repairs take 3 to 5 days."
        self.assertEqual(check(policy, "Repairs take between three and five days.")["missing"], [])
        report = check(policy, "Repairs take at most 6 days.")
        self.assertEqual(report["claims"][0]["verdict"], "supported")
        self.assertEqual(len(report["missing"]), 1)

    def test_caps_and_promises(self):
        example = "You may rent a scooter for up to 3 days."
        self.assertEqual(self.claim(example, "You can rent a scooter for two days.")["verdict"], "supported")
        self.assertEqual(self.claim(example, "You can rent a scooter for 4 days.")["verdict"], "contradicted")
        self.assertEqual(self.claim("Repairs take up to 3 days.", "Repairs take 2 days.")["verdict"], "unsupported")
        for n, verdict in [(2, "contradicted"), (3, "unsupported"), (4, "unsupported"), (5, "supported"), (6, "supported")]:
            c = self.claim("Refunds take 3–5 business days.", f"Refunds take at most {n} business days.")
            self.assertEqual(c["verdict"], verdict)
            if n == 4:
                self.assertIn("5 business days", c["reason"])

    def test_strict_endpoints(self):
        for time, verdict in [
            ("60 minutes", "supported"), ("at least 60 minutes", "supported"),
            ("under 60 minutes", "contradicted"), ("over 60 minutes", "contradicted"),
            ("an hour and a half", "contradicted"),
        ]:
            self.assertEqual(self.claim("The tour lasts 1 hour.", f"The tour lasts {time}.")["verdict"], verdict)

    def test_edits_must_survive_the_entire_policy(self):
        policy = "A light costs $20 per day. A stand costs $8 per day."
        claim = self.claim(policy, "Stands cost $20 each day.")
        self.assertEqual(claim["edit"]["text"], "Stands cost $8 each day.")
        self.assertEqual(self.claim(policy, claim["edit"]["text"])["verdict"], "supported")
        self.assertNotIn("edit", self.claim(policy + " Stands cost $12 each day.", claim["text"]))
        self.assertNotIn("edit", self.claim(policy, "Stands cost $20 each week."))

    def test_all_441_pairs_of_short_windows(self):
        # The oracle counts actual days. The implementation compares endpoints.
        windows = {f"Delivery takes {a} to {b} days.": set(range(a, b + 1))
                   for a in range(1, 7) for b in range(a, 7)}
        for policy, possible in windows.items():
            for answer, promised in windows.items():
                expected = "unsupported"
                if possible <= promised:
                    expected = "supported"
                elif possible.isdisjoint(promised):
                    expected = "contradicted"
                self.assertEqual(self.claim(policy, answer)["verdict"], expected, (policy, answer))

    def test_hours_follow_the_correct_day_and_keep_the_quote(self):
        policy = "The pool closes at 9 pm on weekdays.\nOn weekends it closes at 6 pm."
        for day, verdict in [("Friday", "contradicted"), ("Saturday", "supported")]:
            result = self.claim(policy, f"The pool closes at 18:00 on {day}.")
            self.assertEqual(result["verdict"], verdict)
            self.assertEqual(result["evidence"][0]["line"], 1 if day == "Friday" else 2)
        self.assertEqual(self.claim(policy, "The pool closes at 6 pm.")["verdict"], "unsupported")

    def test_before_and_by_differ_at_the_cutoff(self):
        rule = "We ship parcels received before 3 pm on weekdays the same day."
        reply = "A parcel received at 3 pm on Monday ships that Monday."
        self.assertEqual(self.claim(rule, reply)["verdict"], "unsupported")
        self.assertEqual(self.claim(rule.replace("before", "by"), reply)["verdict"], "supported")

    def test_clock_starts_at_a_named_event(self):
        rule = "Unopened games may be returned within 14 days of delivery."
        reply = "You can return unopened games 12 days after delivery."
        self.assertEqual(self.claim(rule, reply)["verdict"], "supported")
        self.assertEqual(self.claim(rule, reply.replace("delivery", "purchase"))["verdict"], "unsupported")
        self.assertEqual(self.claim(rule, reply.replace("12", "15"))["verdict"], "contradicted")

    def test_frequency_and_threshold(self):
        rule = "You may change your plan once per month."
        self.assertEqual(self.claim(rule, "You can change your plan twice a month.")["verdict"], "contradicted")
        rule = "Orders of £35 or more qualify for free postage."
        reply = "An order of £35 incurs a £4 postage fee."
        self.assertEqual(self.claim(rule, reply)["verdict"], "contradicted")
        self.assertEqual(self.claim(rule, reply.replace("£35", "£34"))["verdict"], "unsupported")

    def test_selecting_an_option_preserves_eligibility(self):
        rule = "You can choose a voucher or a replacement."
        self.assertEqual(self.claim(rule, "A voucher is an option.")["verdict"], "supported")
        for policy, reply in [
            ("Paid members can rent scooters or bikes.", "You may rent scooters."),
            ("Premium plans include phone and email support.", "You can get phone support."),
            ("We support email and phone calls for billing issues.", "You can call us for support."),
            ("We provide free installation for annual subscriptions.", "Installation is free."),
            ("Screen replacements cost $50 plus tax.", "It costs $50 including tax to replace a screen."),
        ]:
            with self.subTest(policy=policy):
                self.assertEqual(self.claim(policy, reply)["verdict"], "unsupported")

    def test_access_level_and_object_must_match(self):
        policy = "Contractors have read-only access to shared reports."
        for action, expected in [("view", "supported"), ("edit", "contradicted")]:
            self.assertEqual(self.claim(policy, f"Contractors can {action} shared reports.")["verdict"], expected)
        self.assertEqual(self.claim(policy, "Contractors can edit private reports.")["verdict"], "unsupported")

    def test_cli_returns_the_same_json_as_the_function(self):
        with tempfile.TemporaryDirectory() as folder:
            ref, reply = Path(folder, "policy.txt"), Path(folder, "answer.txt")
            ref.write_text("The fee is £4.", encoding="utf-8")
            reply.write_text("The fee is £9.", encoding="utf-8")
            output = subprocess.check_output([sys.executable, "checker.py", ref, reply])
            self.assertEqual(json.loads(output), check("The fee is £4.", "The fee is £9."))

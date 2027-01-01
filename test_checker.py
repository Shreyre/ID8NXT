import json
import unittest
from pathlib import Path

from checker import check, split_claims


def verdicts(reference, answer):
    return [r["verdict"] for r in check(reference, answer)]


class CheckerTest(unittest.TestCase):
    def test_example_cases(self):
        data = json.loads(Path(__file__).with_name("cases.json").read_text(encoding="utf-8"))
        for case in data["cases"]:
            with self.subTest(case["name"]):
                self.assertEqual(verdicts(data["reference"], case["answer"]), case["expected"])

    def test_same_number_different_unit_is_not_supported(self):
        self.assertEqual(verdicts("Refunds take 30 days.", "Refunds take 30 hours."), ["partial"])

    def test_number_formats_match(self):
        self.assertEqual(verdicts("The limit is $1,000.00 for two years.",
                                  "The limit is 1000 dollars for 2 years."), ["supported"])

    def test_negation_both_ways(self):
        self.assertEqual(verdicts("Gift cards cannot be refunded.", "Gift cards can be refunded."), ["contradicted"])
        self.assertEqual(verdicts("Gift cards can be refunded.", "Gift cards can’t be refunded."), ["contradicted"])
        self.assertEqual(verdicts("Gift cards cannot be refunded.", "We don't refund gift cards."), ["supported"])

    def test_invented_detail_inside_a_true_sentence_is_flagged(self):
        result = check("Refunds go to the original card.", "Refunds and vouchers go to the original card.")[0]
        self.assertEqual(result["verdict"], "partial")
        self.assertIn("voucher", result["reason"])

    def test_swapping_who_pays_is_not_supported(self):
        self.assertEqual(verdicts("Customers pay for return shipping.", "We pay for return shipping."), ["partial"])
        self.assertEqual(verdicts("Customers pay for return shipping.", "You pay for return shipping."), ["supported"])

    def test_conflict_needs_the_same_subject(self):
        self.assertEqual(verdicts("Express shipping takes 2 business days.",
                                  "Overnight shipping takes 1 business day."), ["partial"])

    def test_negation_only_affects_its_own_clause(self):
        policy = "Parking costs $12 per night and cannot be reserved. Refunds are available, but not on sale items."
        self.assertEqual(verdicts(policy, "Parking costs $12 per night."), ["supported"])
        self.assertEqual(verdicts(policy, "Parking can be reserved."), ["contradicted"])
        self.assertEqual(verdicts(policy, "Refunds are available."), ["partial"])

    def test_splitting(self):
        self.assertEqual(split_claims("It costs $4.99. We open 9 a.m. to 5 p.m. daily.\n- Bring name and address"),
                         ["It costs $4.99.", "We open 9 a.m. to 5 p.m. daily.", "Bring name and address"])

    def test_known_mistakes(self):
        """These verdicts are WRONG. They are pinned so the README stays honest; see "Where it gets it wrong"."""
        for policy, answer, wrong_verdict in [
            ("Sellers refund buyers.", "Buyers refund sellers.", "supported"),
            ("Shipping costs $5 and is free on orders over $50.",
             "Shipping costs $50 and is free on orders over $5.", "supported"),
            ("Items can be returned within 30 days.", "Items can be returned within 20 days.", "contradicted"),
            ("Unopened items can be returned for a refund.", "You get your money back if the box is sealed.", "unsupported"),
        ]:
            with self.subTest(answer):
                self.assertEqual(verdicts(policy, answer), [wrong_verdict])

    def test_empty_inputs(self):
        self.assertEqual(check("Some policy.", " "), [])
        self.assertEqual(verdicts("", "Refunds take 5 days."), ["unsupported"])


if __name__ == "__main__":
    unittest.main()

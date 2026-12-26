"""Targeted regression for an actual source-scope failure, not opportunity evidence."""
import unittest

import public_discovery
import runtime


class NativeSecFootnoteScopeTest(unittest.TestCase):
    question = "What evidence about venue rental coordination establishes prices, costs and operating margin?"
    groups = public_discovery.TOPICS["venue_rental_coordination"][1]

    def spans(self, text):
        result = runtime.evidence_passages(text, self.question, topic_groups=self.groups)
        for span in result:
            self.assertEqual(text[span["start"]:span["end"]], span["quote"])
        return result

    def test_actual_unrelated_sec_footnotes_do_not_form_one_topic(self):
        # Live decision d2e0c8c0523364c7f93b6676, 2015 GoPro 10-K footnotes
        # 1 and 2. Their separately unrelated scopes were incorrectly joined.
        excerpt = (
            "The lease agreements frequently include leasehold improvement incentives, "
            "escalating lease payments, renewal provisions and other provisions which require "
            "us to pay taxes, insurance, maintenance costs or defined rent increases. "
            "(2) We sponsor events, resorts and athletes as part of our marketing efforts."
        )
        self.assertEqual(self.spans(excerpt), [])

    def test_valid_first_and_second_numbered_items_remain_available(self):
        first = "Venue booking rents cost $100 for every hour."
        second = "(2) Event venue rental costs $120 per hour."
        text = first + " " + second
        quotes = [x["quote"] for x in self.spans(text)]
        self.assertIn(first, quotes)
        self.assertIn(second, quotes)
        self.assertNotIn(text, quotes)

    def test_legitimate_neighboring_sentences_still_join(self):
        text = "Our venue hosts weddings. Rental is $100 per hour."
        self.assertIn(text, [x["quote"] for x in self.spans(text)])

    def test_ordinary_bullet_list_and_decimal_remain_readable(self):
        for text, expected in [
            ("Venue rental costs $125.50 per hour. - Capacity is limited.", "Venue rental costs $125.50 per hour."),
            ("(1) Warehouse storage is available. (2) Event venue rental costs $97.25 per hour.", "(2) Event venue rental costs $97.25 per hour."),
            ("Venue booking costs $200 per hour and includes (2) meeting rooms.", "Venue booking costs $200 per hour and includes (2) meeting rooms."),
        ]:
            with self.subTest(text=text):
                self.assertTrue(any(expected in x["quote"] for x in self.spans(text)))


if __name__ == "__main__":
    unittest.main()

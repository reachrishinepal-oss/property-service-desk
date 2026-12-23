"""
PURPOSE: Prove that a reply claiming a ticket the work-order system never returned is replaced, and that honest replies are left alone.
LAYER:   Security/Controls
SESSION: S05
Run:     python -m pytest tests/test_ticket_claims.py   (no Azure calls)
"""
from __future__ import annotations

import unittest

from src.governance.ticket_claims import check_ticket_claim, claims_a_ticket

RAISED = [{"name": "create_ticket", "result": {"ticket_id": 41}}]
SYSTEM_ERROR = [{"name": "create_ticket", "result": {"error": "down", "system_error": True}}]
UNKNOWN_UNIT = [{"name": "create_ticket", "result": {"error": "No unit '999'"}}]


class TicketClaimTests(unittest.TestCase):
    def test_false_claims_are_found(self):
        for reply in ("I have raised a maintenance ticket for unit 300.", "I’ve logged a ticket for you.",
                      "Your ticket has been registered.", "I will now raise a ticket, please wait a moment.",
                      "I'll go ahead and create a ticket.", "A ticket will be raised for your unit.",
                      "Let me register the ticket.", "I am raising a ticket now.",
                      "After checking your unit, I have submitted a maintenance request."):
            with self.subTest(reply=reply):
                self.assertTrue(claims_a_ticket(reply))

    def test_offers_questions_and_conditions_are_not_claims(self):
        for reply in ("To raise a ticket, I need your building and unit number.", "Would you like me to raise a ticket?",
                      "Once you confirm the unit, I will raise a ticket.", "Please tell me your unit number and I will raise a ticket.",
                      "I can raise a ticket for you.", "No ticket has been raised yet.", "I have not raised a ticket.",
                      "Once a ticket has been raised, the response time is 24 hours.", "The gym is open from 05:30 to 23:00."):
            with self.subTest(reply=reply):
                self.assertFalse(claims_a_ticket(reply))

    def test_a_made_up_number_is_replaced_with_the_contact_numbers(self):
        for reply in ("Your ticket number is 1001.", "Ticket number: **1001**", "Ticket #1001 is open.",
                      "Your ticket number for the AC in unit 300 is 1001."):
            for calls in ([], RAISED):
                with self.subTest(reply=reply, calls=calls):
                    text, replaced = check_ticket_claim(reply, [], calls)
                    self.assertTrue(replaced)
                    self.assertIn("community office on 000 0000 (placeholder)", text)
                    self.assertIn("999 (police), 998 (ambulance) or 997 (fire)", text)

    def test_a_returned_number_is_kept_on_this_turn_and_later_ones(self):
        reply = "Your ticket number is 41, raised for Contoso Heights A, unit 300. I have raised a ticket for the AC."
        self.assertEqual(check_ticket_claim(reply, RAISED, RAISED), (reply, False))
        self.assertEqual(check_ticket_claim(reply, [], RAISED), (reply, False))

    def test_system_error_is_replaced_but_an_unknown_unit_is_not(self):
        reply = "I could not find that unit. Please check the number."
        self.assertTrue(check_ticket_claim(reply, SYSTEM_ERROR, SYSTEM_ERROR)[1])
        self.assertFalse(check_ticket_claim(reply, UNKNOWN_UNIT, UNKNOWN_UNIT)[1])
        self.assertFalse(check_ticket_claim("Your ticket number is 41.", SYSTEM_ERROR + RAISED, SYSTEM_ERROR + RAISED)[1])


if __name__ == "__main__":
    unittest.main()

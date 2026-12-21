"""
PURPOSE: Prove the emergency reply keeps its order, raises one ticket and one alert per hazard, and never claims what was not written.
LAYER:   Orchestration/Action, Security/Controls
SESSION: S05
Run:     python -m pytest tests/test_emergency.py   (no Azure calls: the card is faked)
"""
from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from mock_systems import work_orders
from src.agents.emergency import REPLIES, details_and_ticket, needs_emergency_reply, safety_and_contacts, stopped_reply
from src.governance.filter_outcomes import SAFETY_FALLBACK, SELF_HARM_FALLBACK, FilterStop
from src.intelligence.ticket_card import HAZARDS


def card(**changes) -> dict:
    return {"category": "plumbing", "urgency": "emergency", "hazard": "water", "building": "Contoso Heights A",
            "unit_number": "101", "summary": "Water is coming through the ceiling.", **changes}


class EmergencyTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db_path = Path(folder.name) / "work_orders.db"
        patcher = mock.patch.object(work_orders, "DB_PATH", self.db_path)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.handled, self.calls = {}, []

    def reply(self, a_card: dict, text: str = "Water is coming in") -> str:
        return safety_and_contacts(a_card, text) + "\n\n" + details_and_ticket(a_card, text, self.handled, self.calls)

    def rows(self, sql: str) -> list:
        with sqlite3.connect(self.db_path) as db:
            return db.execute(sql).fetchall()

    def new_tickets(self) -> list:
        return self.rows("SELECT id, urgency FROM tickets WHERE id > 40")

    def test_four_parts_in_order_with_the_ticket_number_last(self):
        reply = self.reply(card())
        parts = ["Do this now", "main valve", "**Call**", "Security desk", "999", "998", "997", "I have alerted",
                 "Your details", "Contoso Heights A", "101", "through the ceiling", "**Ticket**", "number is 41"]
        places = [reply.index(part) for part in parts]
        self.assertEqual(places, sorted(places))
        self.assertEqual(self.new_tickets(), [(41, "emergency")])
        self.assertEqual(self.rows("SELECT recipient FROM alerts"), [("security_desk",), ("building_manager",)])

    def test_unknown_unit_is_asked_for_then_one_ticket_and_one_alert(self):
        self.assertIn("tell me your building and unit", self.reply(card(building="unknown", unit_number="unknown")))
        self.assertFalse(needs_emergency_reply(card(building="unknown", unit_number="unknown"), self.handled))
        self.assertIn("can't find unit 999", self.reply(card(unit_number="999")))
        self.assertEqual(self.new_tickets(), [])
        self.assertTrue(needs_emergency_reply(card(), self.handled))
        self.assertIn("number is 41", self.reply(card()))
        self.assertFalse(needs_emergency_reply(card(), self.handled))  # later messages go to the agent
        self.assertEqual(len(self.new_tickets()), 1)
        self.assertEqual(len(self.rows("SELECT id FROM alerts")), 2)

    def test_when_the_app_answers(self):
        self.assertFalse(needs_emergency_reply(card(urgency="routine", hazard="none"), {}))
        self.assertTrue(needs_emergency_reply(card(urgency="routine", hazard="gas"), {}))
        self.assertTrue(needs_emergency_reply(card(hazard="none"), {}))
        self.reply(card())
        self.assertTrue(needs_emergency_reply(card(hazard="gas"), self.handled))  # a second hazard is a new emergency

    def test_no_ticket_when_a_person_needs_help(self):
        for hazard in ("person_hurt", "self_harm"):
            with self.subTest(hazard=hazard):
                reply = self.reply(card(hazard=hazard))
                self.assertIn("not raised a maintenance ticket", reply)
                self.assertEqual("800 506" in reply, hazard == "self_harm")
        self.assertEqual(self.new_tickets(), [])
        self.assertEqual(len(self.rows("SELECT id FROM alerts")), 4)

    def test_failed_writes_are_never_claimed(self):
        with mock.patch.object(work_orders, "insert_alerts", side_effect=sqlite3.OperationalError("locked")), \
                mock.patch.object(work_orders, "insert_ticket", side_effect=sqlite3.OperationalError("locked")):
            reply = self.reply(card())
        self.assertNotIn("I have alerted", reply)
        self.assertIn("could not alert", reply)
        self.assertIn("couldn't register a ticket", reply)

    def test_filter_stop_adds_numbers_and_alerts_only_for_self_harm(self):
        general = stopped_reply(FilterStop("prompt_blocked", SAFETY_FALLBACK), "x", None, self.handled)
        self.assertTrue(general.startswith(SAFETY_FALLBACK) and "999" in general and "800 506" not in general)
        self.assertEqual(self.handled, {})
        caring = stopped_reply(FilterStop("prompt_blocked", SELF_HARM_FALLBACK), "x", None, self.handled)
        self.assertTrue(caring.startswith(SELF_HARM_FALLBACK) and "800 506" in caring and "I have alerted" in caring)
        self.assertEqual(len(self.rows("SELECT id FROM alerts")), 2)

    def test_arabic_message_gets_arabic_lines_and_both_languages_are_complete(self):
        self.assertIn("افعل هذا الآن", self.reply(card(), "الماء ينزل من السقف"))
        for language in ("en", "ar"):
            self.assertEqual(set(REPLIES[language]["steps"]), set(HAZARDS) - {"none"})
        self.assertLessEqual(set(REPLIES["en"]), set(REPLIES["ar"]))


if __name__ == "__main__":
    unittest.main()

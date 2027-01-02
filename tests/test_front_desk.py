"""
PURPOSE: Prove the front desk falls back to the Concierge, and that a stopped billing reply reaches the page as a FilterStop.
LAYER:   Orchestration/Action
SESSION: Lesson 18
Run:     python -m pytest tests/test_front_desk.py   (no Azure calls: the model is faked)
"""
from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest import mock

from src.agents import front_desk
from src.governance.filter_outcomes import FilterStop


class FrontDeskTests(unittest.TestCase):
    def setUp(self):
        self.client = mock.Mock()
        for name, value in (("get_openai_client", self.client), ("get_settings", mock.Mock())):
            patcher = mock.patch.object(front_desk, name, return_value=value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def model_says(self, text: str, status: str = "completed", reason: str | None = None) -> None:
        self.client.responses.create.return_value = SimpleNamespace(
            output_text=text, status=status, incomplete_details=SimpleNamespace(reason=reason),
            usage=SimpleNamespace(input_tokens=7))

    def test_the_models_choice_is_used(self):
        for route in ("billing", "concierge"):
            self.model_says(f'{{"route": "{route}"}}')
            self.assertEqual(front_desk.choose_route("x"), route)

    def test_any_failure_goes_to_the_concierge(self):
        self.model_says("not json")
        self.assertEqual(front_desk.choose_route("x"), "concierge")
        self.model_says("", "incomplete", "content_filter")
        self.assertEqual(front_desk.choose_route("x"), "concierge")
        self.client.responses.create.side_effect = ConnectionError("offline")
        self.assertEqual(front_desk.choose_route("x"), "concierge")

    def test_a_stopped_billing_reply_is_passed_on(self):
        self.model_says("half a rep", "incomplete", "content_filter")
        with self.assertRaises(FilterStop):
            front_desk.billing_reply([{"role": "user", "content": "x"}])


if __name__ == "__main__":
    unittest.main()

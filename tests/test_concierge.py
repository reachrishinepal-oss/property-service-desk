"""
PURPOSE: Prove the Concierge has exactly its three tools (plus the lease tool only when it is set up), and that the chat loop uses one conversation, the pinned version and the last message only.
LAYER:   Orchestration/Action, Security/Controls
SESSION: S05
Run:     python -m pytest tests/test_concierge.py   (no Azure calls: the client is a stand-in)
"""
from __future__ import annotations

import json
import sqlite3
import unittest
from types import SimpleNamespace as Obj
from unittest import mock

from src.agents.concierge import concierge_definition, concierge_tools
from src.tools import work_order_tools as tools

TICKET_ARGUMENTS = json.dumps({"category": "hvac", "urgency": "routine", "building": "Contoso Heights A",
                               "unit_number": "101", "summary": "AC not cooling."})


def message(text: str) -> Obj:
    return Obj(type="message", content=[Obj(type="output_text", text=text)])


def response(*output) -> Obj:
    return Obj(status="completed", output=list(output), usage=Obj(input_tokens=10))


CREATE_CALL = Obj(type="function_call", name="create_ticket", arguments=TICKET_ARGUMENTS, call_id="call_1")


class ConciergeTests(unittest.TestCase):
    def setUp(self):
        self.client = mock.MagicMock()
        self.client.conversations.create.return_value = Obj(id="conv_new")
        for name, value in (("get_openai_client", self.client), ("get_settings", Obj(concierge_version="3"))):
            patcher = mock.patch.object(tools, name, return_value=value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def ask(self, *responses, conversation_id="conv_1", messages=None, chat_calls=None):
        self.client.responses.create.side_effect = responses
        return tools.reply_with_tools(messages or [{"role": "user", "content": "AC broken"}], conversation_id,
                                      [] if chat_calls is None else chat_calls)

    def test_exactly_three_tools_and_none_can_approve(self):
        found = concierge_tools("vs_1")
        self.assertEqual([(tool.type, getattr(tool, "name", None)) for tool in found],
                         [("function", "get_resident"), ("function", "create_ticket"), ("file_search", None)])
        self.assertTrue(found[0].strict and found[1].strict)
        self.assertEqual(found[2].vector_store_ids, ["vs_1"])

    def test_lease_tool_is_added_only_when_both_settings_are_there(self):
        for endpoint, connection, count in (("https://s", "kb", 4), ("https://s", "", 3), ("", "kb", 3)):
            settings = Obj(vector_store_id="vs_1", chat_deployment="m", search_endpoint=endpoint, lease_kb_connection=connection)
            with mock.patch("src.agents.concierge.get_settings", return_value=settings):
                self.assertEqual(len(concierge_definition().tools), count)

    def test_lease_searches_are_logged_with_a_dict_result(self):
        found = {"type": "mcp_call", "name": "knowledge_base_retrieve", "arguments": "{}"}
        chat_calls = []
        reply = self.ask(response(Obj(**found, output="Clause 4", error=None), Obj(**found, output=None, error="403"),
                                  message("The landlord pays.")), chat_calls=chat_calls)[0]
        self.assertEqual(reply, "The landlord pays.")
        self.assertEqual([call["result"] for call in chat_calls], [{"output": "Clause 4"}, {"error": "403"}])

    def test_function_output_goes_back_on_the_same_conversation_and_version(self):
        chat_calls = []
        with mock.patch.dict(tools.FUNCTIONS, create_ticket=lambda **_: {"ticket_id": 41}):
            reply, _, tokens, conversation_id = self.ask(response(CREATE_CALL), response(message("Your ticket number is 41.")),
                                                         chat_calls=chat_calls)
        self.assertEqual((reply, tokens, conversation_id), ("Your ticket number is 41.", 20, "conv_1"))
        self.assertEqual(chat_calls[0]["result"], {"ticket_id": 41})
        for call in self.client.responses.create.call_args_list:
            self.assertEqual(call.kwargs["conversation"], "conv_1")
            self.assertEqual(call.kwargs["extra_body"]["agent_reference"],
                             {"type": "agent_reference", "name": "contoso-concierge", "version": "3"})
        self.assertEqual(self.client.responses.create.call_args.kwargs["input"],
                         [{"type": "function_call_output", "call_id": "call_1", "output": '{"ticket_id": 41}'}])

    def test_new_conversation_gets_the_kept_history_and_a_running_one_only_the_new_message(self):
        chat = [{"role": "user", "content": "Hi"}, {"role": "assistant", "content": "Hello"}, {"role": "user", "content": "Gym hours?"}]
        self.assertEqual(self.ask(response(message("05:30")), conversation_id=None, messages=chat)[3], "conv_new")
        self.assertEqual(self.client.responses.create.call_args.kwargs["input"], chat)
        self.ask(response(message("05:30")), messages=chat)
        self.assertEqual(self.client.responses.create.call_args.kwargs["input"], chat[-1:])

    def test_only_the_last_message_is_shown(self):
        self.assertEqual(self.ask(response(message("Let me check."), message("The gym opens at 05:30.")))[0], "The gym opens at 05:30.")

    def test_a_false_claim_is_replaced_and_ends_the_conversation(self):
        reply, _, _, conversation_id = self.ask(response(message("Your ticket number is 1001.")))
        self.assertIn("I couldn't register a ticket", reply)
        self.assertIsNone(conversation_id)

    def test_a_broken_work_order_system_gives_the_fallback(self):
        with mock.patch.dict(tools.FUNCTIONS, create_ticket=mock.Mock(side_effect=sqlite3.OperationalError("locked"))):
            reply = self.ask(response(CREATE_CALL), response(message("Something went wrong.")))[0]
        self.assertIn("I couldn't register a ticket", reply)


if __name__ == "__main__":
    unittest.main()

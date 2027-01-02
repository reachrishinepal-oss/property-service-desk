"""
PURPOSE: The front desk: choose who answers a resident's message, and write the billing specialist's reply.
LAYER:   Orchestration/Action
SESSION: Lesson 18
"""
from __future__ import annotations

import json

from src.core.config import get_settings
from src.core.foundry import get_openai_client
from src.governance.filter_outcomes import call_with_filter_check

ROUTE_RULE = ("You are the front desk of a property manager. Choose who answers the resident's message. "
              "billing: only about money, such as a charge, payment, invoice or refund. "
              "concierge: everything else, any message that also reports a problem to repair, and whenever you are unsure.")
ROUTE_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["route"],
                "properties": {"route": {"type": "string", "enum": ["billing", "concierge"]}}}
BILLING_RULE = ("You are the billing specialist of Contoso Living, a property manager in Dubai. Reply in at most three sentences. "
                "Write in English if the resident's last message is in English, and in Arabic if it is in Arabic. "
                "You cannot see accounts, payments or invoices, so say that the billing team will check. "
                "Never promise or confirm a refund, an amount, a date or how long it takes (not even 'soon'), "
                "never say that someone will contact the resident, and never say who is right.")


def choose_route(text: str) -> str:
    """Return "billing" or "concierge" for one message. Concierge is the default route: unsure or failed goes there."""
    try:
        # AI-103 2.1.e: strict JSON schema: the model can only answer with one of the two routes, so code can act on it.
        response = call_with_filter_check(lambda: get_openai_client().responses.create(
            model=get_settings().chat_deployment, instructions=ROUTE_RULE, input=text,
            text={"format": {"type": "json_schema", "name": "route", "schema": ROUTE_SCHEMA, "strict": True}}))
        return json.loads(response.output_text)["route"]
    except Exception as error:  # a stopped message goes to the Concierge too, whose own call has the same filter check
        print(f"[front desk] default route used: {type(error).__name__}: {error}")
        return "concierge"


def billing_reply(messages: list[dict]) -> tuple[str, int]:
    """Answer the chat as the billing specialist. Returns the reply and its input tokens; raises FilterStop if it was stopped."""
    # AI-103 2.2.d: a specialist is its own instructions and no tools, so it has no way to look up an account or raise a ticket.
    # AI-103 1.4.a: the same filter check as every other call; the page shows the FilterStop message.
    response = call_with_filter_check(lambda: get_openai_client().responses.create(
        model=get_settings().chat_deployment, instructions=BILLING_RULE, input=messages))
    return response.output_text, response.usage.input_tokens

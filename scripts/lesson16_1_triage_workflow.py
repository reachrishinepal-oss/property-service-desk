"""
PURPOSE: Microsoft's ticket workflow written as code: classify each ticket, check confidence, route billing, draft a reply.
LAYER:   Orchestration/Action
SESSION: Lesson 16 (workflows). Foundry's visual workflow builder was retired on 1 December 2026, so the steps live here.
Run:     python scripts/lesson16_1_triage_workflow.py   (change the lines below and run it again)
Touches: nothing is created or saved. It makes up to six calls to your chat model.
"""
import json

from lab_helpers import DEPLOYMENT, get_openai_client, title

# ---- The lines you change in this lesson ----
CONFIDENCE_NEEDED = 0.6   # then try 1.01: no ticket can pass it
TICKETS = [
    "The AC in my bedroom is blowing warm air since this morning.",
    "How do I book the service lift for moving in?",
    "I was charged twice for the same AC service visit last week.",
]
# ---------------------------------------------

TRIAGE_RULE = ("Classify the resident's message into exactly one category and give your confidence from 0 to 1.\n"
               "Billing: money was charged, refunded or paid wrongly.\n"
               "Technical: something in the flat or building is broken or behaves wrongly.\n"
               "General: how-to questions and information.")
REPLY_RULE = ("You draft a short reply to a resident of Contoso Living (fictional), in at most three sentences. "
              "Do not promise a date, a price or who pays.")
# The shape the classifier must answer in, so the next step can read a field instead of guessing from prose.
TRIAGE_SHAPE = {"type": "object", "additionalProperties": False, "required": ["category", "confidence"],
                "properties": {"category": {"type": "string", "enum": ["Billing", "Technical", "General"]},
                               "confidence": {"type": "number"}}}


def classify(ticket: str) -> dict:
    """The 'Invoke agent' box: one model call that answers in a fixed shape."""
    response = get_openai_client().responses.create(
        model=DEPLOYMENT, instructions=TRIAGE_RULE, input=ticket,
        text={"format": {"type": "json_schema", "name": "triage", "schema": TRIAGE_SHAPE, "strict": True}})
    return json.loads(response.output_text)


def draft_reply(ticket: str, category: str) -> str:
    """The second 'Invoke agent' box: write the reply for a ticket that needs no person."""
    response = get_openai_client().responses.create(
        model=DEPLOYMENT, instructions=REPLY_RULE, input=f"Category: {category}\nMessage: {ticket}")
    return response.output_text.strip()


def run_workflow(tickets: list[str]) -> None:
    # THE BLOCK OF THIS LESSON. AI-103 1.4.c, 2.2.e: the code, not a model, decides which step comes next.
    for number, ticket in enumerate(tickets, start=1):                    # For Each
        title(f"Ticket {number}")
        print(ticket)
        triage = classify(ticket)                                         # Invoke agent -> saved variable
        print(f"  classify     {triage['category']}, confidence {triage['confidence']}")
        if not triage["confidence"] > CONFIDENCE_NEEDED:                  # If/Else
            print("  path         not sure enough -> ask the resident for more detail")
        elif triage["category"] == "Billing":                             # If/Else
            print("  path         billing -> send to a person, no drafted reply")
        else:
            print("  path         draft a reply")
            print(f"  reply        {draft_reply(ticket, triage['category'])}")


if __name__ == "__main__":
    run_workflow(TICKETS)

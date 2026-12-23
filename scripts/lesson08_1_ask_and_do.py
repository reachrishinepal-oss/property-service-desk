"""
PURPOSE: Show the three stages of a function tool on an agent: the agent asks, your program does, the agent answers.
LAYER:   Orchestration/Action
SESSION: Lesson 8 (Microsoft module "Integrate custom tools into your agent")
Run:     python scripts/lesson08_1_ask_and_do.py
"""
import json

from azure.ai.projects.models import FunctionTool, PromptAgentDefinition

from lab_helpers import DEPLOYMENT, get_openai_client, title
from src.core.foundry import get_project_client

# ---- The two lines you change in this lesson ----
RUN_THE_FUNCTION = True   # False = nobody runs the function, as in the VS Code playground
TICKET_NUMBER = 111       # any number you like
# -------------------------------------------------

MESSAGE = "Raise a ticket: the AC is not cooling, Contoso Heights A, unit 102."


# THE FUNCTION. Ordinary Python on your Mac. It only pretends to save a ticket.
def create_ticket(building: str, unit_number: str, category: str) -> str:
    return json.dumps({"ticket_number": TICKET_NUMBER, "building": building, "unit_number": unit_number})


# BLOCK 1, THE ORDER FORM. This description is all that Foundry ever sees of your function.
ticket_tool = FunctionTool(
    name="create_ticket",
    description="Raise a maintenance ticket for a resident.",
    parameters={
        "type": "object",
        "properties": {
            "building": {"type": "string"},
            "unit_number": {"type": "string"},
            "category": {"type": "string", "enum": ["plumbing", "electrical", "hvac"]},
        },
        "required": ["building", "unit_number", "category"],
        "additionalProperties": False,
    },
    strict=True,
)


def main() -> None:
    project, client = get_project_client(), get_openai_client()
    # AI-103 2.2.a: save a practice agent that holds the order form. It is deleted at the end.
    agent = project.agents.create_version(agent_name="lesson08-agent", definition=PromptAgentDefinition(
        model=DEPLOYMENT, tools=[ticket_tool],
        instructions="You are the resident service desk for Contoso Living. Use create_ticket to raise a ticket, "
                     "then tell the resident the ticket number."))
    reference = {"agent_reference": {"name": agent.name, "type": "agent_reference"}}
    conversation = client.conversations.create()
    try:
        # BLOCK 2, THE LOOP. AI-103 2.2.c: ask, do, answer.
        response = client.responses.create(conversation=conversation.id, input=MESSAGE, extra_body=reference)

        results = []
        for item in response.output:
            if item.type == "function_call":
                title("1. THE AGENT ASKS")
                print(f"   please run: {item.name}\n   with:       {item.arguments}")
                if RUN_THE_FUNCTION:
                    result = create_ticket(**json.loads(item.arguments))
                    results.append({"type": "function_call_output", "call_id": item.call_id, "output": result})
                    title("2. YOUR PROGRAM DOES IT")
                    print(f"   result:     {result}")

        if results:
            response = client.responses.create(conversation=conversation.id, input=results, extra_body=reference)
            title("3. THE AGENT ANSWERS")
            print(f"   {response.output_text}")
        elif not RUN_THE_FUNCTION:
            title("STOPPED HERE, AS EXPECTED")
            print("   Nobody ran the function, so there is no ticket and no answer.")
        else:
            title("THE AGENT DID NOT ASK THIS TIME")
            print(f"   It replied: {response.output_text}\n   This can happen. Run the script once more.")
    finally:
        client.conversations.delete(conversation.id)
        project.agents.delete_version(agent_name=agent.name, agent_version=agent.version)


if __name__ == "__main__":
    main()

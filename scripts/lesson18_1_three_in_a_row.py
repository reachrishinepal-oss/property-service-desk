"""
PURPOSE: Lesson 18, step 1. Microsoft's exercise with a resident's message: three agents in a fixed
         order. One sums it up, one labels it, one says what to do next.
LAYER:   Orchestration/Action. Practice only: nothing in your software changes.
RUN:     from the capstone folder:  ../env-agent-framework/bin/python scripts/lesson18_1_three_in_a_row.py
"""
import asyncio
import os
from pathlib import Path

from agent_framework.foundry import FoundryChatClient
from agent_framework.orchestrations import SequentialBuilder
from azure.identity import DefaultAzureCredential
from dotenv import load_dotenv

# ---- the lines to change ----
ACTION_GOES_FIRST = True   # True: the third desk works before the other two
FEEDBACK = ("The technician fixed our AC quickly and was very polite. "
            "It would help if we got a message when he is on the way.")
# -----------------------------

load_dotenv(Path(__file__).resolve().parents[1] / ".env")


async def main() -> None:
    client = FoundryChatClient(
        project_endpoint=os.environ["FOUNDRY_PROJECT_ENDPOINT"],
        model=os.environ["CHAT_DEPLOYMENT"],
        credential=DefaultAzureCredential(),   # keyless, like the rest of your project
    )
    summarizer = client.as_agent(
        name="summarizer",
        instructions="Summarise the resident's feedback in one short, neutral sentence.")
    classifier = client.as_agent(
        name="classifier",
        instructions="Label the feedback with exactly one of: Positive, Negative, Feature request.")
    action = client.as_agent(
        name="action",
        instructions="From the summary and the label above, suggest the next action in one short sentence. "
                     "If there is no summary or label above, reply only: I have no summary or label to work from.")

    order = [action, summarizer, classifier] if ACTION_GOES_FIRST else [summarizer, classifier, action]

    # AI-103 2.2.d: sequential orchestration: a fixed order, and each agent reads what came before it.
    workflow = SequentialBuilder(participants=order, output_from="all").build()
    result = await workflow.run(f"Resident feedback: {FEEDBACK}")

    print(f"Resident: {FEEDBACK}\n")
    for number, response in enumerate(result.get_outputs(), start=1):
        for message in response.messages:
            print(f"{number}. [{message.author_name}] {message.text}")


asyncio.run(main())

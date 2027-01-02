"""
PURPOSE: Lesson 17, step 1. An agent written in your own code with Microsoft Agent Framework:
         instructions, one tool, and (if you switch it on) a pause for your yes before the tool runs.
LAYER:   Orchestration/Action. Practice only: nothing in your software changes and nothing is sent.
RUN:     from the capstone folder:  ../env-agent-framework/bin/python scripts/lesson17_1_agent_in_code.py
"""
import asyncio
import os
from pathlib import Path
from typing import Annotated

from agent_framework import Agent, Message, tool
from agent_framework.foundry import FoundryChatClient
from azure.identity import DefaultAzureCredential
from dotenv import load_dotenv
from pydantic import Field

# ---- the lines to change ----
ASK_ME_FIRST = False   # True: the agent must get your yes before the tool runs
REQUEST = ("The AC in unit 1204 needs a new fan motor. The contractor quotes AED 1450. "
           "Send the estimate to the community manager.")
# -----------------------------

load_dotenv(Path(__file__).resolve().parents[1] / ".env")


# AI-103 2.2.a: a function tool. The names, types and descriptions below are what the model reads.
@tool(approval_mode="always_require" if ASK_ME_FIRST else "never_require")
def send_estimate(
    unit: Annotated[str, Field(description="The unit number")],
    amount_aed: Annotated[float, Field(description="The quoted amount in AED")],
    work: Annotated[str, Field(description="The work to be done, in one line")],
) -> str:
    """Send a repair estimate to the community manager."""
    print(f"\n  >> your function is running: unit {unit}, AED {amount_aed:,.0f}, {work}")
    return "Sent to the community manager (practice only)."


async def main() -> None:
    client = FoundryChatClient(
        project_endpoint=os.environ["FOUNDRY_PROJECT_ENDPOINT"],
        model=os.environ["CHAT_DEPLOYMENT"],
        credential=DefaultAzureCredential(),   # keyless, like the rest of your project
    )
    async with Agent(
        client=client,
        name="EstimateAgent",
        instructions="You handle repair estimates for a property manager. Use your tool to send them. Answer in two sentences.",
        tools=[send_estimate],
    ) as agent:
        session = agent.create_session()   # the memory of this one conversation
        print(f"You: {REQUEST}")
        response = await agent.run(REQUEST, session=session)

        # Only happens with ASK_ME_FIRST = True: the run stops here until you answer.
        while response.user_input_requests:
            answers = []
            for request in response.user_input_requests:
                call = request.function_call
                print(f"\nWAITING. The agent wants to run {call.name} with {call.arguments}")
                approved = input("Allow it? y or n: ").strip().lower() == "y"
                answers.append(Message("user", [request.to_function_approval_response(approved)]))
            response = await agent.run(answers, session=session)

        print(f"\nAgent: {response.text}")


asyncio.run(main())

"""
PURPOSE: Lesson 18, step 2. A front desk agent reads a resident's message and hands it to one
         specialist. Anything it cannot place goes to a person (the default route).
LAYER:   Orchestration/Action. Practice only: nothing in your software changes.
RUN:     from the capstone folder:  ../env-agent-framework/bin/python scripts/lesson18_2_handover.py
"""
import asyncio
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from agent_framework import AgentExecutorResponse, Case, Default, WorkflowBuilder, WorkflowContext, executor
from agent_framework.foundry import FoundryChatClient
from azure.identity import DefaultAzureCredential
from dotenv import load_dotenv
from pydantic import BaseModel
from typing_extensions import Never

# ---- the lines to change ----
BILLING_DESK_OPEN = False    # False: the billing route is removed
MESSAGES = [
    "My AC is blowing warm air.",
    "I was charged twice for this month's service fee.",
    "Can I keep a falcon on my balcony?",
]
# -----------------------------

load_dotenv(Path(__file__).resolve().parents[1] / ".env")


class Route(BaseModel):
    """The only answer the front desk is allowed to give."""
    specialist: Literal["maintenance", "billing", "other"]
    reason: str


@dataclass
class Handover:
    specialist: str
    reason: str
    message: str


def build_workflow(client):
    front_desk = client.as_agent(
        name="front_desk",
        instructions="You are a property front desk. Choose who should handle the resident's message: "
                     "maintenance for anything broken, billing for money and charges, other for everything else.",
        default_options={"response_format": Route},
    )
    maintenance = client.as_agent(
        name="maintenance",
        instructions="You are the maintenance desk. Reply in one sentence. Never promise a time or a price.")
    billing = client.as_agent(
        name="billing",
        instructions="You are the billing desk. Reply in one sentence. Never promise a refund.")

    @executor(id="read_route")
    async def read_route(response: AgentExecutorResponse, ctx: WorkflowContext[Handover]) -> None:
        route = Route.model_validate_json(response.agent_response.text)
        await ctx.send_message(Handover(route.specialist, route.reason, response.full_conversation[0].text))

    @executor(id="maintenance_desk")
    async def maintenance_desk(handover: Handover, ctx: WorkflowContext[Never, str]) -> None:
        reply = await maintenance.run(handover.message)
        await ctx.yield_output(f"maintenance: {reply.text}")

    @executor(id="billing_desk")
    async def billing_desk(handover: Handover, ctx: WorkflowContext[Never, str]) -> None:
        reply = await billing.run(handover.message)
        await ctx.yield_output(f"billing: {reply.text}")

    @executor(id="a_person")
    async def a_person(handover: Handover, ctx: WorkflowContext[Never, str]) -> None:
        await ctx.yield_output("a person: no model writes this. It waits for a member of staff.")

    # AI-103 2.2.d: handoff as a switch-case: the first case that matches wins, and Default catches the rest.
    cases = [Case(condition=lambda h: h.specialist == "maintenance", target=maintenance_desk)]
    if BILLING_DESK_OPEN:
        cases.append(Case(condition=lambda h: h.specialist == "billing", target=billing_desk))
    cases.append(Default(target=a_person))

    return (
        WorkflowBuilder(start_executor=front_desk,
                        output_from=[c.target for c in cases])
        .add_edge(front_desk, read_route)
        .add_switch_case_edge_group(read_route, cases)
        .build()
    )


async def main() -> None:
    client = FoundryChatClient(
        project_endpoint=os.environ["FOUNDRY_PROJECT_ENDPOINT"],
        model=os.environ["CHAT_DEPLOYMENT"],
        credential=DefaultAzureCredential(),
    )
    for message in MESSAGES:
        result = await build_workflow(client).run(message)   # a fresh workflow for each message
        print(f"\nResident: {message}")
        for output in result.get_outputs():
            print(f"  -> {output}")


asyncio.run(main())

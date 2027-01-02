"""
PURPOSE: Lesson 18, step 3. Ask three contractor agents for a price at the same time, then let
         plain code pick the cheapest and apply your approval rule from lesson 16.
LAYER:   Orchestration/Action, Security/Controls. Practice only: the contractors and prices are made up.
RUN:     from the capstone folder:  ../env-agent-framework/bin/python scripts/lesson18_3_three_quotes.py
"""
import asyncio
import os
import sys
import time
from pathlib import Path

from agent_framework.foundry import FoundryChatClient
from agent_framework.orchestrations import ConcurrentBuilder
from azure.identity import DefaultAzureCredential
from dotenv import load_dotenv
from pydantic import BaseModel

CAPSTONE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CAPSTONE))
from src.governance.approval import needs_approval  # noqa: E402  (your rule from lesson 16)

# ---- the lines to change ----
PRICES = {"CoolAir": 1450, "DesertTech": 900, "GulfFix": 1320}   # made-up quotes in AED
JOB = "Replace the fan motor of a split AC unit. The landlord pays."
# -----------------------------

load_dotenv(CAPSTONE / ".env")


class Quote(BaseModel):
    price_aed: int
    can_visit: str


def contractors(client) -> list:
    return [client.as_agent(
        name=name,
        instructions=f"You are the contractor {name}. Your price for this job is AED {price}. "
                     "Give that price and when you can visit.",
        default_options={"response_format": Quote},
    ) for name, price in PRICES.items()]


async def main() -> None:
    client = FoundryChatClient(
        project_endpoint=os.environ["FOUNDRY_PROJECT_ENDPOINT"],
        model=os.environ["CHAT_DEPLOYMENT"],
        credential=DefaultAzureCredential(),
    )

    await contractors(client)[0].run("Hello")   # one call first, so signing in is not timed

    started = time.perf_counter()
    for agent in contractors(client):        # one after another, for comparison
        await agent.run(JOB)
    one_by_one = time.perf_counter() - started

    # AI-103 2.2.d: concurrent orchestration: the same task goes to every agent at once (fan out, then fan in).
    workflow = ConcurrentBuilder(participants=contractors(client)).build()
    started = time.perf_counter()
    result = await workflow.run(JOB)
    at_once = time.perf_counter() - started

    quotes = {}
    for response in result.get_outputs():
        for message in response.messages:
            quotes[message.author_name] = Quote.model_validate_json(message.text)

    for name, quote in quotes.items():
        print(f"{name:<12}AED {quote.price_aed:<7,}{quote.can_visit}")
    cheapest = min(quotes, key=lambda name: quotes[name].price_aed)
    price = quotes[cheapest].price_aed
    print(f"\nCheapest (picked by code): {cheapest}, AED {price:,}")
    print("Needs a manager's approval:", "YES" if needs_approval(price, "landlord") else "NO")
    print(f"\nOne after another: {one_by_one:.1f} seconds. At the same time: {at_once:.1f} seconds.")


asyncio.run(main())

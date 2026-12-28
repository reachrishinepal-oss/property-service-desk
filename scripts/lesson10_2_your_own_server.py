"""
PURPOSE: Start your own MCP server, ask it what tools it has, and lend them to an agent.
LAYER:   Orchestration/Action
SESSION: Lesson 10 (Microsoft module "Integrate MCP tools with Azure AI agents")
Run:     python scripts/lesson10_2_your_own_server.py
"""
import asyncio
import json
import sys

from azure.ai.projects.models import FunctionTool, PromptAgentDefinition
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from lab_helpers import DEPLOYMENT, REPO_ROOT, get_openai_client, title
from src.core.foundry import get_project_client

# ---- The two lines you change in this lesson ----
SERVER = "scripts.lesson10_server"              # stop 4 uses "src.tools.mcp_server"
QUESTION = "Which spare parts should we reorder?"
# -------------------------------------------------

INSTRUCTIONS = ("You help the maintenance team of Contoso Living. Use every tool that helps, and never guess. "
                "Reorder a part if fewer than 10 are in stock and more than 15 were used last week, "
                "unless it is already on order. For tickets, give each ticket number with its unit and status.")


async def main() -> None:
    server = StdioServerParameters(command=sys.executable, args=["-m", SERVER], cwd=str(REPO_ROOT))
    async with stdio_client(server) as (read, write), ClientSession(read, write) as session:
        await session.initialize()

        # AI-103 2.2.c: DISCOVERY. This script names no tool. It asks the server what it offers.
        offered = (await session.list_tools()).tools
        title("1. THE SERVER SAYS WHAT IT OFFERS")
        for tool in offered:
            print(f"   {tool.name}: {tool.description}")
        # A local server cannot be reached by Foundry, so each tool is handed to the agent as a function tool.
        tools = [FunctionTool(name=tool.name, description=tool.description,
                              parameters=tool.input_schema, strict=False) for tool in offered]
        await ask_agent(session, tools)


async def ask_agent(session: ClientSession, tools: list) -> None:
    project, client = get_project_client(), get_openai_client()
    agent = project.agents.create_version(agent_name="lesson10-own-server", definition=PromptAgentDefinition(
        model=DEPLOYMENT, tools=tools, instructions=INSTRUCTIONS))
    reference = {"agent_reference": {"name": agent.name, "type": "agent_reference"}}
    conversation = client.conversations.create()
    try:
        response = client.responses.create(conversation=conversation.id, input=QUESTION, extra_body=reference)
        for _ in range(5):
            results = []
            for item in response.output:
                if item.type == "function_call":
                    # The agent asks, your program passes the request to the server.
                    answer = await session.call_tool(item.name, json.loads(item.arguments))
                    text = "\n".join(part.text for part in answer.content if part.type == "text")
                    title("2. YOUR PROGRAM CALLS THE SERVER")
                    print(f"   {item.name} {item.arguments}\n   got: {' '.join(text.split())[:300]}")
                    results.append({"type": "function_call_output", "call_id": item.call_id, "output": text})
            if not results:
                break
            response = client.responses.create(conversation=conversation.id, input=results, extra_body=reference)
        title("3. THE AGENT ANSWERS")
        print(f"   {response.output_text}")
    finally:
        client.conversations.delete(conversation.id)
        project.agents.delete_version(agent_name=agent.name, agent_version=agent.version)


if __name__ == "__main__":
    asyncio.run(main())

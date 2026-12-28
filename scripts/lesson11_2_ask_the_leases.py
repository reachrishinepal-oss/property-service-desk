"""
PURPOSE: Give an agent the lease knowledge base as a tool, and watch what it searches for, what comes back and what it says.
LAYER:   Orchestration/Action, Context/Retrieval
SESSION: Lesson 11 (Microsoft module "Build knowledge-enhanced AI agents with Foundry IQ")
Run:     python scripts/lesson11_2_ask_the_leases.py   (after lesson11_1, and after your project's role is given)
"""
import os
import sys

from azure.ai.projects.models import MCPTool, PromptAgentDefinition

from lab_helpers import DEPLOYMENT, get_openai_client, title
from src.core.foundry import get_project_client

# ---- The lines you change in this lesson ----
QUESTION = "I live in Contoso Gardens. Can I charge an electric car in my parking space?"
STRICT_RULES = True   # False = no "only from the lease" rule, and no sentence for "not found"
# ---------------------------------------------

SEARCH = os.getenv("SEARCH_ENDPOINT", "").strip().rstrip("/")
CONNECTION = os.getenv("LEASE_KB_CONNECTION", "").strip()

LOOSE = "You help residents with questions about their lease. Search the knowledge base. Be helpful. Under 80 words."
# BLOCK 2, THE RULES: when to search, how to cite, what to say when the answer is not there.
STRICT = ("You answer residents' questions about their lease. Always search the knowledge base first. "
          "Answer only from what it returns, and name the building and the clause you used. "
          "If the passages do not answer the question, say: 'Your lease does not say. Please ask the community office.' "
          "Under 80 words.")


def lease_tool(search_endpoint: str, connection: str) -> MCPTool:
    # BLOCK 1, THE TOOL. AI-103 2.2.b: the knowledge base is an MCP server with one tool, knowledge_base_retrieve.
    return MCPTool(
        server_label="lease-knowledge",
        server_url=f"{search_endpoint}/knowledgebases/contoso-leases/mcp?api-version=2026-11-01-preview",
        require_approval="never",                      # it only reads
        allowed_tools=["knowledge_base_retrieve"],
        project_connection_id=connection,              # how the project signs in to the search service
    )


def main() -> None:
    if not SEARCH or not CONNECTION:
        print("   STOPPED  .env needs SEARCH_ENDPOINT and LEASE_KB_CONNECTION. Script 1 prints the second one.")
        sys.exit(1)
    project, client = get_project_client(), get_openai_client()
    agent = project.agents.create_version(agent_name="lesson11-lease-agent", definition=PromptAgentDefinition(
        model=DEPLOYMENT, tools=[lease_tool(SEARCH, CONNECTION)], instructions=STRICT if STRICT_RULES else LOOSE))
    try:
        title("YOU ASK")
        print(f"   {QUESTION}   (strict rules: {STRICT_RULES})")
        response = client.responses.create(
            input=QUESTION, extra_body={"agent_reference": {"name": agent.name, "type": "agent_reference"}})
        for item in response.output:
            if item.type == "mcp_call":
                title("THE AGENT SEARCHED")
                print(f"   for: {item.arguments}")
                if item.error:
                    print(f"   IT FAILED: {item.error}")
                print(f"   got back:\n{(item.output or '')[:700]}")
        title("THE AGENT ANSWERS")
        print(f"   {response.output_text}")
    finally:
        project.agents.delete_version(agent_name=agent.name, agent_version=agent.version)


if __name__ == "__main__":
    main()

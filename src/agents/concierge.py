"""
PURPOSE: Define the Concierge agent in code (model, instructions, three tools, and the lease knowledge tool when it is set up) and save it to the Foundry project as a new version.
LAYER:   Orchestration/Action, Security/Controls (which tools the agent may use)
SESSION: S05 (lease knowledge tool added in Lesson 11)
"""
from __future__ import annotations

from azure.ai.projects.models import FileSearchTool, FunctionTool, MCPTool, PromptAgentDefinition

from src.core.config import CONCIERGE_NAME, get_settings
from src.core.foundry import get_project_client
from src.intelligence.resident_chat import load_system_message
from src.tools.work_order_tools import TOOLS


def concierge_tools(vector_store_id: str) -> list:
    """The three tools the Concierge has: get_resident, create_ticket and file_search."""
    # AI-103 2.2.c: function tools are only described here; the app still runs them. file_search runs inside Foundry.
    functions = [FunctionTool(name=tool["name"], description=tool["description"],
                              parameters=tool["parameters"], strict=tool["strict"]) for tool in TOOLS]
    # AI-103 1.4.d: least privilege: there is no approval or spending tool, so no wording can make the agent approve money.
    return functions + [FileSearchTool(vector_store_ids=[vector_store_id])]


def lease_tool(search_endpoint: str, connection: str) -> MCPTool:
    """The lease knowledge base (Foundry IQ) as a tool."""
    # AI-103 2.2.b: the knowledge base is an MCP server with one tool, knowledge_base_retrieve. Foundry calls it, not this app.
    return MCPTool(
        server_label="lease-knowledge",
        server_url=f"{search_endpoint}/knowledgebases/contoso-leases/mcp?api-version=2026-11-01-preview",
        require_approval="never",                      # it only reads
        allowed_tools=["knowledge_base_retrieve"],
        project_connection_id=connection,              # how the project signs in to the search service
    )


def concierge_definition() -> PromptAgentDefinition:
    """The agent's model, instructions and tools in one place."""
    settings = get_settings()
    if not settings.vector_store_id:
        raise RuntimeError("VECTOR_STORE_ID is missing in .env, so the agent would have no rules to search.")
    tools = concierge_tools(settings.vector_store_id)
    # AI-103 5.1.e: connect the lease knowledge base to the agent, only when both settings are in .env.
    if settings.search_endpoint and settings.lease_kb_connection:
        tools.append(lease_tool(settings.search_endpoint, settings.lease_kb_connection))
    # AI-103 2.2.a: a prompt agent is a model, instructions and tools. No code of ours runs inside it.
    return PromptAgentDefinition(model=settings.chat_deployment, instructions=load_system_message(), tools=tools)


def save_concierge() -> str:
    """Save the definition to the Foundry project and return the new version number."""
    # AI-103 2.2.a: create_version under the same agent name adds a new version; earlier versions stay as they were.
    agent = get_project_client().agents.create_version(agent_name=CONCIERGE_NAME, definition=concierge_definition())
    return agent.version

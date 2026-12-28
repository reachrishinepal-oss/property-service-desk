"""
PURPOSE: Give an agent the tools of a server on the internet (Microsoft Learn's MCP server) and decide each call yourself.
LAYER:   Orchestration/Action, Security/Controls (approval)
SESSION: Lesson 10 (Microsoft module "Integrate MCP tools with Azure AI agents")
Run:     python scripts/lesson10_1_remote_mcp.py
"""
from azure.ai.projects.models import MCPTool, PromptAgentDefinition
from openai.types.responses.response_input_param import McpApprovalResponse

from lab_helpers import DEPLOYMENT, get_openai_client, title
from src.core.foundry import get_project_client

# ---- The lines you change in this lesson ----
REQUIRE_APPROVAL = "always"   # "never" = the agent uses the server without asking you
APPROVE = False                # False = you say no
# ---------------------------------------------

QUESTION = "Search Microsoft's documentation: what does require_approval do on an MCP tool in Foundry Agent Service?"

# BLOCK 1, THE ADDRESS. No functions, no forms: only where the server is and whether to ask first.
mcp_tool = MCPTool(
    server_label="api-specs",
    server_url="https://learn.microsoft.com/api/mcp",
    require_approval=REQUIRE_APPROVAL,
)


def main() -> None:
    project, client = get_project_client(), get_openai_client()
    # This agent is NOT deleted at the end, so you can look at it in the Foundry portal.
    agent = project.agents.create_version(agent_name="lesson10-agent", definition=PromptAgentDefinition(
        model=DEPLOYMENT, tools=[mcp_tool],
        instructions="Answer from Microsoft's documentation, using your MCP tools. Keep it under 120 words. "
                     "If you could not use a tool, say so in your first sentence."))
    reference = {"agent_reference": {"name": agent.name, "type": "agent_reference"}}
    conversation = client.conversations.create()
    try:
        response = client.responses.create(conversation=conversation.id, input=QUESTION, extra_body=reference)

        # BLOCK 2, THE APPROVAL LOOP. AI-103 1.4.d: the agent pauses until your program says yes or no.
        for _ in range(4):
            approvals = []
            for item in response.output:
                if item.type == "mcp_list_tools":
                    title("THE SERVER SAYS WHAT IT OFFERS")
                    print("   " + ", ".join(tool.name for tool in item.tools))
                elif item.type == "mcp_approval_request":
                    title("THE AGENT WANTS TO USE A TOOL")
                    print(f"   tool: {item.name}\n   with: {item.arguments}\n   your answer: {'YES' if APPROVE else 'NO'}")
                    approvals.append(McpApprovalResponse(
                        type="mcp_approval_response", approve=APPROVE, approval_request_id=item.id))
                elif item.type == "mcp_call":
                    title("THE TOOL WAS USED")
                    print(f"   {item.name}, run by Foundry, not by your Mac")
            if not approvals:
                break
            response = client.responses.create(input=approvals, previous_response_id=response.id, extra_body=reference)

        title("THE AGENT ANSWERS")
        print(f"   {response.output_text or '(no text: it was still asking when the script stopped)'}")
    finally:
        client.conversations.delete(conversation.id)


if __name__ == "__main__":
    main()

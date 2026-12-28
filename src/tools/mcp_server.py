"""
PURPOSE: The work-order system offered as an MCP server: two tools that only read tickets.
LAYER:   Orchestration/Action, Integration/Experience
SESSION: Lesson 10 (Microsoft module "Integrate MCP tools with Azure AI agents")
Run:     not by hand. An MCP client starts it with python -m src.tools.mcp_server
"""
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from mock_systems import work_orders

mcp = MCPServer("Contoso work orders")


def public_fields(ticket: dict) -> dict:
    # AI-103 1.4.d: only these five fields leave the server; what the resident typed (summary) stays behind.
    return {"ticket_id": ticket["id"], "unit": ticket["unit_number"], "category": ticket["category"],
            "urgency": ticket["urgency"], "status": ticket["status"]}


# AI-103 2.2.c: @mcp.tool() publishes the function; its name and docstring become the description the model reads.
@mcp.tool()
def open_tickets(building: str) -> list[dict]:
    """Open maintenance tickets in one building, given the full building name."""
    if building not in work_orders.BUILDINGS:
        raise ToolError(f"Unknown building. Use one of: {', '.join(work_orders.BUILDINGS)}.")
    return [public_fields(t) for t in work_orders.read_tickets() if t["building"] == building and t["status"] == "open"]


# AI-103 2.2.c: the second published tool, also read-only: this server has no tool that changes a ticket.
@mcp.tool()
def ticket_status(ticket_id: int) -> dict:
    """The unit, category, urgency and status of one ticket, given its number."""
    for ticket in work_orders.read_tickets():
        if ticket["id"] == ticket_id:
            return public_fields(ticket)
    raise ToolError(f"No ticket has the number {ticket_id}.")


if __name__ == "__main__":
    mcp.run()  # stdio: stdout carries the protocol, so this file prints nothing

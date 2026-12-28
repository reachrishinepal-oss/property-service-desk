"""
PURPOSE: A small practice MCP server: two tools about invented spare parts, and a third that you switch on.
LAYER:   Context/Retrieval (tools offered by a server)
SESSION: Lesson 10 (Microsoft module "Integrate MCP tools with Azure AI agents")
Run:     not by hand. lesson10_2_your_own_server.py starts it.
"""
from mcp.server.mcpserver import MCPServer

# ---- The line you change in this lesson ----
OFFER_THIRD_TOOL = True   # True = one more tool; the other script stays as it is
# --------------------------------------------

mcp = MCPServer("Contoso spare parts")


# BLOCK 3, A TOOL ON A SERVER. The line with @ publishes the function; its name and docstring become the description.
@mcp.tool()
def get_stock_levels() -> dict:
    """Spare parts in the store room now."""
    return {"AC filter": 6, "Tap washer": 42, "LED bulb": 8, "Door lock battery": 30}


@mcp.tool()
def get_used_last_week() -> dict:
    """Spare parts used last week."""
    return {"AC filter": 22, "Tap washer": 4, "LED bulb": 18, "Door lock battery": 3}


if OFFER_THIRD_TOOL:
    @mcp.tool()
    def get_parts_on_order() -> dict:
        """Spare parts already ordered and arriving this week."""
        return {"AC filter": 40}


if __name__ == "__main__":
    mcp.run()   # talks over stdio: the program that started it, on this Mac

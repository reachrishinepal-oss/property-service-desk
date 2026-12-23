"""
PURPOSE: Show the same question sent two ways: your app carrying instructions and tools on every call, and a Foundry agent that holds them in the project.
LAYER:   Orchestration/Action
SESSION: S05
Concept:   an app with tools versus an agent (who stores the instructions and tools, who keeps the conversation).
Watch for: what each call carries. The agent call has no instructions and no tools in it, only a conversation id and an agent name.
Run:       python scripts/try_agent_vs_app.py
"""
from agent_helpers import ask_agent, function_tool, temporary_agent
from lab_helpers import DEPLOYMENT, get_openai_client, title

# Try changing:
QUESTION = "In one sentence, say hello and tell me what you can help with."  # needs no tool, so each route makes one call
INSTRUCTIONS = ("You are the resident service desk assistant for Contoso Living, a property manager in Dubai. "
                "Answer briefly. Never share another resident's details.")
TOOL = function_tool("get_approved_contacts", "Look up an approved contact for residents.",
                     {"kind": {"type": "string", "enum": ["ambulance", "police", "security_desk"]}})


def main() -> None:
    client = get_openai_client()
    title("Route A: your app sends everything on every call")
    # AI-103 2.1.a: the app resends the instructions and the tool list with each call; nothing is stored for it.
    tool_dict = {"type": "function", "name": TOOL.name, "description": TOOL.description,
                 "parameters": TOOL.parameters, "strict": True}
    response = client.responses.create(model=DEPLOYMENT, instructions=INSTRUCTIONS, tools=[tool_dict], input=QUESTION)
    print(f"   sent: model={DEPLOYMENT}, instructions={len(INSTRUCTIONS)} characters, tools=1, input={QUESTION!r}")
    print(f"   reply: {response.output_text}")
    print(f"   input tokens: {response.usage.input_tokens}")

    title("Route B: an agent version stored in your project")
    with temporary_agent("s05-desk-agent", INSTRUCTIONS, [TOOL]) as agent:
        print(f"   created: agent {agent.name}, version {agent.version} (instructions and tool now live in the project)")
        result = ask_agent(agent, QUESTION, functions={})
        print(f"   sent: a conversation id and agent_reference name={agent.name}; no instructions, no tools")
        print(f"   reply: {result['text']}")
        print(f"   input tokens: {result['input_tokens']}")
    print("   deleted the agent version again.")


if __name__ == "__main__":
    main()

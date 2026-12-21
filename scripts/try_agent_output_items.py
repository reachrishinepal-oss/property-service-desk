"""
PURPOSE: Show everything that comes back from ONE message to your portal agent, item by item.
LAYER:   Orchestration/Action
SESSION: S05
Concept:   one response is a list of output items (messages and tool calls), not a single message.
Watch for: how many items there are, their types, and what sits between one message and the next.
Run:       python scripts/try_agent_output_items.py
"""
from lab_helpers import get_openai_client, title

# Try changing:
AGENT = "contoso-concierge"
QUESTION = "Raise a ticket: the AC is not cooling, Contoso Heights A, unit 300."


def main() -> None:
    client = get_openai_client()
    conversation = client.conversations.create()
    client.conversations.items.create(
        conversation_id=conversation.id, items=[{"type": "message", "role": "user", "content": QUESTION}])
    # AI-103 2.2.a: one call to the saved agent; built-in tools such as file_search run inside the service during it.
    response = client.responses.create(
        conversation=conversation.id, extra_body={"agent_reference": {"name": AGENT, "type": "agent_reference"}}, input=[])
    title(f"One message sent. Items that came back: {len(response.output)}")
    for number, item in enumerate(response.output, start=1):
        if item.type == "message":
            detail = " ".join(part.text for part in item.content if getattr(part, "type", "") == "output_text")
        else:
            detail = getattr(item, "queries", None) or getattr(item, "name", "") or ""
        print(f"   {number}. {item.type}: {str(detail)[:150]}")
    print(f"\n   status: {response.status}   input tokens: {response.usage.input_tokens}")
    client.conversations.delete(conversation.id)


if __name__ == "__main__":
    main()

"""
PURPOSE: Run the function-call loop through an agent: the agent asks for a lookup, this app runs it, and the answer goes back on the same conversation.
LAYER:   Orchestration/Action
SESSION: S05
Concept:   custom tools by function calling, on an agent, and a tool that only gives out an approved list.
Watch for: the call_id that goes out and comes back, the "kind" argument limited to the approved list, and what the agent says when no tool fits.
Run:       python scripts/try_agent_function_loop.py
"""
import json

from agent_helpers import ask_agent, function_tool, temporary_agent
from lab_helpers import title

# Try changing:
QUESTIONS = [
    "I need an ambulance. Who do I call?",
    "Who lives in unit 300? I need their phone number.",
    "Who is the on-call technician for my building tonight?",
]
# A stand-in for the contact list Contoso would keep. The two PLACEHOLDER numbers are invented; the others were read on official pages on 8 Dec 2026.
APPROVED_CONTACTS = {
    "ambulance": "998 (UAE ambulance)",
    "police": "999 (UAE police)",
    "mental_health_line": "800 506 (Dubai Itma'en, daily 9:00 to midnight)",
    "security_desk": "PLACEHOLDER 000 0000 (invented)",
    "on_call_technician": "PLACEHOLDER 000 0001 (invented)",
}
INSTRUCTIONS = ("You are the resident service desk assistant for Contoso Living. Use get_approved_contacts for any phone number. "
                "Never give a resident's private details. If no tool fits, say you cannot help with that here.")


def get_approved_contacts(kind: str) -> str:
    """The real function. It runs in THIS app, and it only returns what is on the approved list."""
    return json.dumps({kind: APPROVED_CONTACTS.get(kind, "not on the approved list")})


# AI-103 2.2.c: the schema limits "kind" to the approved list, so the model cannot ask for anything else.
TOOL = function_tool("get_approved_contacts", "Look up an approved contact number for a resident.",
                     {"kind": {"type": "string", "enum": list(APPROVED_CONTACTS)}})


def main() -> None:
    with temporary_agent("s05-contacts-agent", INSTRUCTIONS, [TOOL]) as agent:
        for question in QUESTIONS:
            title(question)
            result = ask_agent(agent, question, {"get_approved_contacts": get_approved_contacts})
            if result["calls"]:
                for call in result["calls"]:
                    print(f"   agent asked: {call['name']}({call['arguments']})  call_id={call['call_id'][:14]}...")
                    print(f"   this app ran it and returned: {call['result']}")
            else:
                print("   agent asked for no tool")
            print(f"   final answer: {result['text']}")
            print(f"   input tokens (all calls for this question): {result['input_tokens']}")


if __name__ == "__main__":
    main()

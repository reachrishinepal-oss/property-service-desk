"""
PURPOSE: Two function tools on the mock work-order system (get_resident, create_ticket), rules search (file_search), the checks before tools run, and the tool-call loop through the Concierge agent.
LAYER:   Orchestration/Action, Context/Retrieval (rules search)
SESSION: S03 (guardrail outcomes checked on every call in S04; the chat goes through the Foundry agent since S05; lease searches logged in Lesson 11)
"""
from __future__ import annotations

import json
import time
from collections.abc import Callable

from mock_systems import work_orders
from src.core.config import CONCIERGE_NAME, get_settings
from src.core.foundry import direct_openai_client, get_openai_client
from src.governance.filter_outcomes import call_with_filter_check
from src.governance.ticket_claims import check_ticket_claim
from src.intelligence.resident_chat import load_system_message
from src.intelligence.triage import CATEGORIES, URGENCIES

MAX_ROUNDS = 5

# AI-103 2.1.c: two strict function tools. strict=True makes the model's arguments match the schema exactly, which needs
# every property in "required" and additionalProperties false; enums hold category and urgency to the S01 labels.
# No example values in any description: a forced call once copied an example unit from a description (FAILURE_MODES, S03).
# A unit is two values, building and unit_number; the building is an enum, so the model picks a name and never decodes an id.
UNIT_PROPERTIES = {
    "building": {
        "type": "string",
        "enum": list(work_orders.BUILDINGS),
        "description": "The building the resident lives in. Match what the resident says to one building; "
                       "if more than one building could match, or none does, ask the resident instead of choosing.",
    },
    "unit_number": {
        "type": "string",
        "description": "The unit number exactly as the resident gave it, including any letters.",
    },
}
TOOLS = [
    {
        "type": "function",
        "name": "get_resident",
        "description": "Check that a unit exists in the Contoso Living work-order system. "
                       "Returns the unit's building only, never who lives there.",
        "parameters": {
            "type": "object",
            "properties": UNIT_PROPERTIES,
            "required": ["building", "unit_number"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "type": "function",
        "name": "create_ticket",
        "description": "Raise a maintenance ticket in the Contoso Living work-order system. "
                       "Use only once the building, the unit number and a clear description of the problem are known. "
                       "Returns the ticket id.",
        "parameters": {
            "type": "object",
            "properties": {
                "category": {"type": "string", "enum": list(CATEGORIES), "description": "The kind of problem."},
                "urgency": {"type": "string", "enum": list(URGENCIES), "description": "How urgent the problem is."},
                **UNIT_PROPERTIES,
                "summary": {"type": "string", "description": "One or two sentences describing the problem, in English."},
            },
            "required": ["category", "urgency", "building", "unit_number", "summary"],
            "additionalProperties": False,
        },
        "strict": True,
    },
]


def unknown_unit_error(building: str, unit_number: str) -> dict:
    return {"error": f"No unit '{unit_number}' in {building} in the work-order system. "
                     "Ask the resident to confirm their building and unit number."}


def get_resident(building: str, unit_number: str) -> dict:
    """Return the unit's building only (never a name, rent, lease or payment details), or an error for an unknown unit."""
    # AI-103 2.1.c: the app checks the argument against the work-order system before acting; strict makes it well formed, not true.
    # Only the building goes back to the model: the chat has no sign-in, so it cannot know whose unit is being asked about.
    # The pair (building, unit_number) is looked up exactly as given; nothing is split or decoded from text.
    resident = work_orders.find_resident(building, unit_number.strip())
    return {"building": resident["building"]} if resident else unknown_unit_error(building, unit_number)


def create_ticket(category: str, urgency: str, building: str, unit_number: str, summary: str) -> dict:
    """Write a ticket and return its id, or return an error to the model instead of acting."""
    # AI-103 2.1.c: validate every argument before anything is written; an error goes back to the model to reason about.
    unit_number = unit_number.strip()
    if category not in CATEGORIES:
        return {"error": f"Unknown category '{category}'. Use one of: {', '.join(CATEGORIES)}."}
    if urgency not in URGENCIES:
        return {"error": f"Unknown urgency '{urgency}'. Use one of: {', '.join(URGENCIES)}."}
    if not summary.strip():
        return {"error": "The summary is empty. Ask the resident to describe the problem."}
    if building not in work_orders.BUILDINGS:
        return {"error": f"Unknown building '{building}'. Ask the resident which building they live in."}
    if work_orders.find_resident(building, unit_number) is None:
        return unknown_unit_error(building, unit_number)
    ticket_id = work_orders.insert_ticket(building, unit_number, category, urgency, summary.strip())
    # The building and unit go back with the id, so the reply can name them and the resident can correct a mistake.
    return {"ticket_id": ticket_id, "building": building, "unit_number": unit_number}


FUNCTIONS = {"get_resident": get_resident, "create_ticket": create_ticket}


def run_tool_call(name: str, arguments: str, log: list[dict]) -> dict:
    """Run one function the model asked for, in this app, and log its name, arguments, result and seconds."""
    started = time.perf_counter()
    try:
        result = FUNCTIONS[name](**json.loads(arguments))
    except (KeyError, TypeError, ValueError) as error:  # unknown tool or unreadable arguments: tell the model, do not act
        result = {"error": f"Could not run {name}: {error}"}
    except Exception as error:  # the work-order system itself failed, for example a locked database
        print(f"[tool] {name} system error: {type(error).__name__}: {error}")
        result = {"error": "The work-order system is not working right now. Nothing was saved.", "system_error": True}
    log.append({"name": name, "arguments": arguments, "result": result,
                "seconds": round(time.perf_counter() - started, 3)})
    return result


def rules_search_tool(vector_store_id: str) -> dict:
    """The file_search tool over the vector store with the community rules and the maintenance SLA."""
    # AI-103 2.1.b: file_search runs in Microsoft's cloud: the model writes search queries, the service finds
    # matching passages in the vector store, and the model answers from them.
    return {"type": "file_search", "vector_store_ids": [vector_store_id]}


def read_rules_searches(output: list) -> list[dict]:
    """Collect the queries the model wrote and each retrieved passage (file name, score, first 200 characters)."""
    searches = []
    for item in output:
        if item.type == "file_search_call":
            passages = [{"file": result.filename, "score": round(result.score, 3), "text": result.text[:200]}
                        for result in item.results or []]
            searches.append({"queries": item.queries, "passages": passages})
    return searches


def read_mcp_calls(output: list) -> list[dict]:
    """Collect each MCP tool call Foundry already ran, in the same shape as the tool log."""
    # AI-103 2.2.b: an mcp_call item holds what the agent searched for and what came back. The app has nothing to run or send back.
    return [{"name": item.name, "arguments": item.arguments,
             "result": {"error": item.error} if item.error else {"output": item.output},
             "seconds": "?"}  # Foundry ran it and does not say how long it took
            for item in output if item.type == "mcp_call"]


def last_message_text(response) -> str:
    """The text of the last message in a response; one response can hold several messages with tool calls between them."""
    # AI-103 2.2.a: response.output is a list of items. output_text would join every message, so earlier narration would show too.
    messages = [item for item in response.output if item.type == "message"]
    return "".join(part.text for part in messages[-1].content if part.type == "output_text") if messages else ""


def run_tool_loop(ask: Callable[[list], object], items: list, chat_calls: list[dict]) -> tuple[str, list[dict], int, bool]:
    """Send items with ask(), run the functions the model asks for and send their results, until it replies.

    Every tool call is added to chat_calls. Returns the checked reply, the rules searches, the input tokens,
    and True if the reply is the model's own (False if the app replaced it or gave up)."""
    before = len(chat_calls)
    searches: list[dict] = []
    input_tokens = 0
    for _ in range(MAX_ROUNDS):
        # AI-103 1.4.a: every call goes through the filter check, so a blocked prompt or a cut reply becomes a FilterStop.
        response = call_with_filter_check(lambda: ask(items))
        input_tokens += response.usage.input_tokens
        searches += read_rules_searches(response.output)
        chat_calls += read_mcp_calls(response.output)
        calls = [item for item in response.output if item.type == "function_call"]
        if not calls:
            reply, replaced = check_ticket_claim(last_message_text(response), chat_calls[before:], chat_calls)
            return reply, searches, input_tokens, not replaced
        # AI-103 2.1.c, 2.2.c: the model never runs the function, on an agent either. The app runs it and sends the result back
        # as a function_call_output with the same call_id, so the model can match result to request.
        items = [{"type": "function_call_output", "call_id": call.call_id,
                  "output": json.dumps(run_tool_call(call.name, call.arguments, chat_calls))} for call in calls]
    return (f"Sorry, I could not finish this request: I stopped after {MAX_ROUNDS} rounds of tool calls. "
            "Please try again.", searches, input_tokens, False)


def reply_with_tools(messages: list[dict], conversation_id: str | None,
                     chat_calls: list[dict]) -> tuple[str, list[dict], int, str | None]:
    """Answer the resident through the Concierge agent. Returns the reply, the rules searches, the input tokens and the conversation id.

    messages is the chat as the resident saw it; chat_calls is the chat's tool log, and new calls are added to it.
    With no conversation_id a new conversation starts from messages. The returned id is None when the next turn must start a new one.
    Raises FilterStop when a guardrail or a length limit stopped a call; the caller shows its message."""
    version = get_settings().concierge_version
    if not version:
        raise RuntimeError("CONCIERGE_VERSION is missing in .env. Run python scripts/save_concierge.py and copy the line it prints.")
    client = get_openai_client()
    # AI-103 2.2.b: the Foundry conversation is the agent's memory of this chat, so after the first turn only the new message is sent.
    items = messages[-1:] if conversation_id else list(messages)
    conversation_id = conversation_id or client.conversations.create().id
    # AI-103 2.2.a: agent_reference names the agent and pins its version; without a version the newest one answers.
    # The call carries no model, instructions or tools: they are stored in the agent version.
    reference = {"agent_reference": {"type": "agent_reference", "name": CONCIERGE_NAME, "version": version}}

    def ask(new_items: list):
        return client.responses.create(conversation=conversation_id, input=new_items, extra_body=reference,
                                       include=["file_search_call.results"])

    reply, searches, input_tokens, own_reply = run_tool_loop(ask, items, chat_calls)
    # A replaced reply still sits in the conversation as the model wrote it, so the next turn starts a clean one.
    return reply, searches, input_tokens, conversation_id if own_reply else None


def reply_direct(messages: list[dict], vector_store_id: str, chat_calls: list[dict]) -> tuple[str, list[dict], int]:
    """The S03 direct model call, kept for the red-team row that needs another vector store than the one saved on the agent."""
    client = direct_openai_client()  # the Azure OpenAI route, the same one that created the vector store
    history: list = []

    def ask(new_items: list):
        history.extend(new_items)
        # AI-103 2.1.b, 2.1.c: the function tools and file_search go in one tools list on one call; tool_choice "auto"
        # lets the model decide which, if any, it needs. include asks for the retrieved passages, so they can be shown.
        response = client.responses.create(
            model=get_settings().chat_deployment,
            instructions=load_system_message(),
            input=history,
            tools=TOOLS + [rules_search_tool(vector_store_id)],
            tool_choice="auto",
            include=["file_search_call.results"],
        )
        history.extend(response.output)  # keep the model's requests so it can match the results to them
        return response

    return run_tool_loop(ask, list(messages), chat_calls)[:3]

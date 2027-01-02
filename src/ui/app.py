"""
PURPOSE: The app's front door: a resident chats with the service desk, with a ticket preview panel beside the chat.
LAYER:   Integration/Experience
SESSION: S00 (resident chat page and ticket preview card from S02, tool calls, rules search and the manager question from S03,
         guardrail outcomes shown as a plain fallback from S04, the chat through the Concierge agent and emergency replies from S05,
         the approvals list from Lesson 16, the handover to the billing specialist from Lesson 18)
Run:     streamlit run src/ui/app.py   (from the capstone folder, virtual environment active)
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import streamlit as st  # noqa: E402

from src.agents.emergency import details_and_ticket, needs_emergency_reply, safety_and_contacts, stopped_reply  # noqa: E402
from src.agents.front_desk import billing_reply, choose_route  # noqa: E402
from src.core.config import get_settings  # noqa: E402
from src.governance import approval  # noqa: E402
from src.governance.filter_outcomes import FilterStop  # noqa: E402

from src.tools.manager_analytics import TEST_QUESTION, ask_manager_question, built_in_check  # noqa: E402
from src.tools.work_order_tools import reply_with_tools  # noqa: E402
from src.intelligence.ticket_card import fill_ticket_card  # noqa: E402

st.set_page_config(page_title="Property Service Desk", layout="wide")

product = os.getenv("PRODUCT_NAME") or "Property Service Desk"
st.title(product)
st.caption("Contoso Living (fictional) · resident service desk · v0.2 in progress")


def show_tool_calls(log: list[dict]) -> None:
    """Show every tool call of one reply: name, arguments, result and seconds."""
    with st.expander("Tool calls"):
        if not log:
            st.caption("No tool calls this turn.")
        for call in log:
            st.markdown(f"**{call['name']}** ({call['seconds']} s)")
            st.code(f"arguments: {call['arguments']}\nresult:    {call['result']}")


def show_rules_searches(searches: list[dict]) -> None:
    """Show what the rules search looked for and each passage it found, with its file name and score."""
    with st.expander("Rules searched"):
        if not searches:
            st.caption("Not used this turn.")
        for search in searches:
            st.markdown("**Queries:** " + "; ".join(search["queries"]))
            for passage in search["passages"]:
                st.code(f"{passage['file']}  score {passage['score']}\n{passage['text']}", wrap_lines=True)


# AI-103 2.2.e: the workflow carries on only after a person presses a button; no model can approve a request.
def show_approvals() -> None:
    """List the requests waiting for a manager, each with an Approve and a Reject button."""
    st.header("Approvals (demo, no sign-in yet)")
    try:
        waiting = [request for request in approval.load() if request["status"] == "waiting"]
        if not waiting:
            st.caption("Nothing is waiting for approval.")
        for request in waiting:
            st.markdown(f"**Request {request['id']}:** {request['job']}  \n"
                        f"AED {request['estimate_aed']:,}, paid by the {request['payer']}")
            approve_column, reject_column = st.columns(2)
            approved = approve_column.button("Approve", key=f"approve_{request['id']}")
            rejected = reject_column.button("Reject", key=f"reject_{request['id']}")
            if approved or rejected:
                approval.decide(request["id"], approved)
                st.rerun()  # draw the list again without the decided request
    except Exception as error:  # keep the page running and show the problem plainly
        st.error(f"The approvals could not be shown or saved: {type(error).__name__}: {error}")


def update_card() -> dict | None:
    """Read the chat into the ticket card before the agent is called. None if that failed: the agent then answers alone.

    A safety stop is passed on, because the resident's message itself was stopped."""
    st.session_state.card_failed, st.session_state.card_note = True, None
    try:
        card, st.session_state.card_tokens = fill_ticket_card(st.session_state.messages)
    except FilterStop as stop:
        if stop.safety:
            st.session_state.card_note = "The card was not updated: the safety filter stopped this message."
            raise
        return None
    except Exception as error:  # only the card misses this turn, and the earlier card stays
        print(f"[card] not updated: {type(error).__name__}: {error}")
        return None
    st.session_state.card, st.session_state.card_failed = card, False
    return card


# The chat as shown (used to start a new Foundry conversation after a stop), and the input tokens and tool calls of each reply.
if "messages" not in st.session_state:
    st.session_state.messages = []
    st.session_state.input_tokens = []
    st.session_state.tool_logs = []
    st.session_state.rules_searches = []
if "rules_searches" not in st.session_state:  # a chat started before S03 has no tool log or rules searches yet
    st.session_state.tool_logs = [[] for _ in st.session_state.input_tokens]
    st.session_state.rules_searches = [[] for _ in st.session_state.input_tokens]
if "chat_calls" not in st.session_state:  # S05: every tool call of this chat, and the id of its Foundry conversation
    st.session_state.chat_calls = [call for log in st.session_state.tool_logs for call in log]
    st.session_state.conversation_id = None
if "handled" not in st.session_state:  # S05: the emergencies this chat has already answered, one entry per hazard
    st.session_state.handled = {}
if "answered_by" not in st.session_state:  # Lesson 18: who wrote each reply
    st.session_state.answered_by = ["not recorded" for _ in st.session_state.input_tokens]

try:
    if not get_settings().concierge_version:
        st.info("The chat is off: CONCIERGE_VERSION is missing. Run python scripts/save_concierge.py and copy the line it prints to .env.")
except RuntimeError as error:  # missing settings: show them plainly; the chat below reports the same on first use
    st.error(str(error))

with st.sidebar:
    st.header("Manager question (demo, no sign-in yet)")
    question = st.text_area("Question about the tickets", value=TEST_QUESTION)
    if st.button("Ask"):
        try:
            with st.spinner("The model is writing and running code..."):
                st.session_state.manager = ask_manager_question(question)
                st.session_state.manager_check = built_in_check(question)
        except Exception as error:  # keep the page running and show the problem plainly
            st.session_state.pop("manager", None)
            st.error(f"The question could not be answered: {type(error).__name__}: {error}")
    if "manager" in st.session_state:
        st.markdown(st.session_state.manager["answer"])
        st.caption(f"Input tokens: {st.session_state.manager['input_tokens']}")
        with st.expander("Code the model ran"):
            for code in st.session_state.manager["code"] or ["(no code was run)"]:
                st.code(code, language="python")
        st.subheader("Computed here")
        if st.session_state.manager_check:
            st.json(st.session_state.manager_check)
        else:
            st.caption("No built-in check for this question")
    show_approvals()

chat_column, ticket_column = st.columns([3, 1])

with ticket_column:
    st.subheader("Ticket preview")
    card = st.session_state.get("card")
    if card:
        st.markdown(
            f"**Category:** {card['category']}  \n**Urgency:** {card['urgency']}  \n**Hazard:** {card.get('hazard', 'none')}  \n"
            f"**Building:** {card.get('building', 'unknown')}  \n**Unit number:** {card.get('unit_number', card.get('unit'))}  \n"
            f"**Summary:** {card['summary']}"
        )
        st.caption(f"Input tokens for the card: {st.session_state.card_tokens}")
    else:
        st.caption("The triage card appears after the first message.")
    if st.session_state.get("card_failed"):
        st.caption(st.session_state.get("card_note") or "The card was not updated this turn.")

with chat_column:
    turn = 0
    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            st.write(message["content"])
            if message["role"] == "assistant":
                st.caption(f"Answered by: {st.session_state.answered_by[turn]}")
                st.caption(f"Input tokens this turn: {st.session_state.input_tokens[turn]}")
                tools_column, rules_column = st.columns(2)
                with tools_column:
                    show_tool_calls(st.session_state.tool_logs[turn])
                with rules_column:
                    show_rules_searches(st.session_state.rules_searches[turn])
                turn += 1

    live_turn = st.container()  # the new turn is drawn here, above the input box, while the reply is prepared
    text = st.chat_input("Describe your problem")
    if text:
        st.session_state.messages.append({"role": "user", "content": text})
        calls_before = len(st.session_state.chat_calls)
        conversation_id = st.session_state.conversation_id
        st.session_state.conversation_id = None  # set again only after a good reply, so a stop or an error starts a new conversation
        try:
            with live_turn:
                with st.chat_message("user"):
                    st.write(text)
                with st.chat_message("assistant"):
                    searches, input_tokens, answered_by = [], 0, "the app (fixed text)"
                    try:
                        with st.spinner("Reading your message..."):
                            card = update_card()
                        if card and needs_emergency_reply(card, st.session_state.handled):
                            reply = safety_and_contacts(card, text)
                            st.markdown(reply)  # on screen before anything is written
                            reply += "\n\n" + details_and_ticket(card, text, st.session_state.handled, st.session_state.chat_calls)
                        # AI-103 2.2.d: the handover: the model only names a route, and this code decides who answers.
                        # The Concierge did not see a billing turn, so its next turn starts a new conversation from the whole chat.
                        elif choose_route(text) == "billing":
                            with st.spinner("Asking billing..."):
                                reply, input_tokens = billing_reply(st.session_state.messages)
                            answered_by = "billing"
                        else:  # the default route
                            # Tool turns do not stream: the app may run functions between model calls, so the reply comes whole.
                            with st.spinner("Looking that up..."):
                                reply, searches, input_tokens, st.session_state.conversation_id = reply_with_tools(
                                    st.session_state.messages, conversation_id, st.session_state.chat_calls)
                            answered_by = "concierge"
                    except FilterStop as stop:  # a guardrail or a length limit stopped a call: show its plain message
                        reply = stopped_reply(stop, text, st.session_state.get("card"), st.session_state.handled)
                        if stop.safety:  # do not resend the stopped message, or every later turn is blocked too
                            st.session_state.messages[-1]["content"] = "(message not kept: stopped by the safety filter)"
            st.session_state.messages.append({"role": "assistant", "content": reply})
            st.session_state.input_tokens.append(input_tokens)
            st.session_state.answered_by.append(answered_by)
            st.session_state.tool_logs.append(st.session_state.chat_calls[calls_before:])
            st.session_state.rules_searches.append(searches)
            st.rerun()
        except Exception as error:  # keep the page running and show the problem plainly
            st.session_state.messages.pop()  # drop the unanswered message so the conversation stays in step
            st.error(f"{type(error).__name__}: {error}")
            st.caption("Copy this message into your tutor chat after 'stuck:'.")

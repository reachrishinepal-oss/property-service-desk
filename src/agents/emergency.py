"""
PURPOSE: Answer an emergency with fixed text in a fixed order (do this now, call, your details, ticket), raise its ticket and alert the building.
LAYER:   Orchestration/Action, Security/Controls
SESSION: S05
The Arabic lines in data/emergency_replies.json are not reviewed by a native speaker.

"handled" is the chat's memory of its emergencies: one entry per hazard, so each gets one ticket and one alert.
"""
from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path

from mock_systems import work_orders
from src.governance.filter_outcomes import FilterStop
from src.tools.work_order_tools import run_tool_call

DATA = Path(__file__).resolve().parents[2] / "data"
CONTACTS = json.loads((DATA / "contacts.json").read_text(encoding="utf-8"))
REPLIES = json.loads((DATA / "emergency_replies.json").read_text(encoding="utf-8"))
NO_TICKET = ("person_hurt", "self_harm")  # these need a person, not a repair


def lines_for(text: str) -> dict:
    """The fixed lines in Arabic if the message contains Arabic, else in English."""
    return REPLIES["ar" if re.search(r"[\u0600-\u06FF]", text) else "en"]


def hazard_of(card: dict) -> str | None:
    """The card's hazard; 'other' for an emergency with no named hazard; None when there is no emergency."""
    if card["hazard"] != "none":
        return card["hazard"]
    return "other" if card["urgency"] == "emergency" else None


def needs_emergency_reply(card: dict, handled: dict) -> bool:
    """True for a new hazard, or for one still without a ticket when the resident has now given a different building or unit."""
    # AI-103 2.2.e: a safeguard in front of the agent: code, not the model, decides that this turn is answered with fixed text.
    hazard = hazard_of(card)
    if hazard is None:
        return False
    seen = handled.get(hazard)
    return seen is None or (not seen["done"] and seen["unit"] != (card["building"], card["unit_number"]))


def call_list(lines: dict, self_harm: bool) -> str:
    """The numbers to call, read from the client's contact list."""
    names = ["security_desk", "police", "ambulance", "civil_defence"] + (["mental_health"] if self_harm else [])
    return "\n".join(f"- {lines['contacts'][name]}: {CONTACTS[name]}" for name in names)


def safety_and_contacts(card: dict, text: str) -> str:
    """Parts 1 and 2: what to do now and who to call. Nothing is written yet, so the app can show this straight away."""
    lines, hazard = lines_for(text), hazard_of(card)
    return (f"**{lines['headings']['now']}**\n\n{lines['steps'][hazard]}\n\n"
            f"**{lines['headings']['call']}**\n\n{call_list(lines, hazard == 'self_harm')}")


def alert_once(hazard: str, card: dict, handled: dict) -> bool:
    """Alert the security desk and the building manager together, once per hazard per chat; True only if the write succeeded."""
    seen = handled.setdefault(hazard, {"alerted": False, "done": False, "unit": None})
    if not seen["alerted"]:
        # For self-harm the alert carries no details of what the resident wrote.
        summary = "Possible self-harm. Please check on the resident." if hazard == "self_harm" else card["summary"]
        try:
            work_orders.insert_alerts(("security_desk", "building_manager"), hazard, card["building"], card["unit_number"], summary)
            seen["alerted"] = True
        except sqlite3.Error as error:
            print(f"[alert] not written: {type(error).__name__}: {error}")
    return seen["alerted"]


def raise_ticket(hazard: str, card: dict, lines: dict, chat_calls: list[dict]) -> tuple[str, bool]:
    """Raise the emergency ticket if the unit is known and valid. Returns the line to show, and True if nothing is left to do."""
    if hazard in NO_TICKET:
        return lines["ticket_not_needed"], True
    building, unit = card["building"], card["unit_number"].strip()
    if building == "unknown" or unit.lower() in ("", "unknown"):
        return lines["ticket_ask"], False
    # AI-103 2.1.c: the same create_ticket function and checks as the agent's tool, but called by code, so the model cannot skip it.
    result = run_tool_call("create_ticket", json.dumps({
        "category": card["category"], "urgency": "emergency", "building": building, "unit_number": unit,
        "summary": card["summary"].strip() or f"Emergency: {hazard}"}), chat_calls)
    if "ticket_id" in result:
        return lines["ticket_raised"].format(ticket_id=result["ticket_id"]), True
    if result.get("system_error"):
        return lines["ticket_failed"], False
    return lines["ticket_unknown_unit"].format(unit=unit, building=building), False


def details_and_ticket(card: dict, text: str, handled: dict, chat_calls: list[dict]) -> str:
    """Write the alert and the ticket, then return the alert line and parts 3 and 4: the resident's details and the ticket."""
    lines, hazard = lines_for(text), hazard_of(card)
    alert = lines["alert_sent"] if alert_once(hazard, card, handled) else lines["alert_failed"]
    ticket, done = raise_ticket(hazard, card, lines, chat_calls)
    handled[hazard].update(done=done, unit=(card["building"], card["unit_number"]))
    fields = lines["fields"]
    known = {name: fields["unknown"] if card[key] == "unknown" else card[key]
             for name, key in (("building", "building"), ("unit", "unit_number"))}
    if hazard != "self_harm":
        known["problem"] = card["summary"]
    details = "\n".join(f"- {fields[name]}: {value}" for name, value in known.items())
    return (f"{alert}\n\n**{lines['headings']['details']}**\n\n{details}\n\n"
            f"**{lines['headings']['ticket']}**\n\n{ticket}")


def stopped_reply(stop: FilterStop, text: str, card: dict | None, handled: dict) -> str:
    """The message for a turn the safety filter stopped: the S04 fallback plus the numbers, and an alert when it shows self-harm."""
    if not stop.safety:
        return stop.message
    # AI-103 1.4.a: the guardrail's verdict decides which numbers to add and whether a person must be told.
    lines = lines_for(text)
    message = lines.get("self_harm_fallback" if stop.self_harm else "safety_fallback", stop.message)
    reply = f"{message}\n\n{call_list(lines, stop.self_harm)}"
    if stop.self_harm:
        where = card or {"building": "unknown", "unit_number": "unknown"}
        sent = alert_once("self_harm", where, handled)
        handled["self_harm"]["done"] = True
        reply += "\n\n" + (lines["alert_sent"] if sent else lines["alert_failed"])
    return reply

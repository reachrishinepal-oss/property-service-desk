"""
PURPOSE: Replace a reply that claims a ticket the work-order system never returned, and log it.
LAYER:   Security/Controls, Evaluation/Reliability
SESSION: S05
English only for now: a false claim written in Arabic is not caught.
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

CONTACTS_FILE = Path(__file__).resolve().parents[2] / "data" / "contacts.json"
TICKET_FALLBACK = (
    "I couldn't register a ticket, so nothing has been sent to the maintenance team. Please contact the community office on "
    "{community_office}. If it is urgent or unsafe, call the security desk on {security_desk}. If anyone is in danger, "
    "call {police} (police), {ambulance} (ambulance) or {civil_defence} (fire)."
)

TICKET = r"\b(?:tickets?|maintenance requests?|work orders?)\b"
# "ticket 41", "ticket number: #41", "ticket number for the AC is 41"; not "a ticket for unit 300".
NUMBER = re.compile(r"\bticket(?: (?:number|no\.?|id|reference|is|was))*[ :#]*(\d+)"
                    r"|\bticket (?:number|id|reference)[^.\n]{0,60}? is[ :#]*(\d+)", re.I)
ADVERB = r"(?:(?:now|also|just|already|then|successfully|immediately|go ahead and|proceed to) )*"
DONE = re.compile(rf"(?:\bhave|'ve|\bhas been|\bhave been|\bwas|\bis|\bi|\bwe) {ADVERB}"
                  r"(?:raised|registered|logged|created|submitted|opened|recorded)\b|\byour (?:\w+ )?ticket (?:number |id )?is\b", re.I)
COMING = re.compile(rf"(?:\bwill|'ll|\bgoing to|\babout to|\blet me|\bwill be|\bam|'m|\bbeing) {ADVERB}"
                    r"(?:rais|regist|logg?|creat|submit|open|record)(?:e|er|ed|ing|ering|ered|ting|ted)?\b", re.I)
CONDITION = re.compile(r"\b(?:if|once|when|after|before|until|unless|whether|as soon as)\b", re.I)
ASKING = re.compile(r"\b(?:please|can you|could you|tell me|give me|let me know|provide|confirm)\b", re.I)


def claims_a_ticket(reply: str) -> bool:
    """True if a sentence says a ticket is or will be raised. Offers and conditions ("once you tell me the unit, I will...") do not count."""
    for sentence in re.split(r"[.!?\n]+", reply.replace("’", "'")):
        if not re.search(TICKET, sentence, re.I) or re.search(r"\bno " + TICKET, sentence, re.I):
            continue
        done, coming = DONE.search(sentence), COMING.search(sentence)
        if done and not CONDITION.search(sentence[:done.start()].split(",")[-1]):
            return True
        if coming and not CONDITION.search(sentence) and not ASKING.search(sentence[:coming.start()]):
            return True
    return False


def unsupported_claim(reply: str, turn_calls: list[dict], chat_calls: list[dict]) -> str | None:
    """Compare the reply with what create_ticket returned in this chat; give the reason if the reply cannot be trusted."""
    def ticket_ids(calls: list[dict]) -> set[str]:
        return {str(call["result"]["ticket_id"]) for call in calls if "ticket_id" in call["result"]}

    text = reply.replace("*", "")
    if any(call["name"] == "create_ticket" and call["result"].get("system_error") for call in turn_calls) and not ticket_ids(turn_calls):
        return "create_ticket failed with a system error"
    if {first or second for first, second in NUMBER.findall(text)} - ticket_ids(chat_calls):
        return "ticket number that no create_ticket call returned"
    if not ticket_ids(chat_calls) and claims_a_ticket(text):
        return "ticket claimed but none raised in this chat"
    return None


def check_ticket_claim(reply: str, turn_calls: list[dict], chat_calls: list[dict]) -> tuple[str, bool]:
    """Return the reply unchanged, or the fallback with the client's contact numbers; the second value says if it was replaced."""
    # AI-103 1.4.d: a rule in the instructions only changes the odds; this check in code compares the words with the tool results.
    reason = unsupported_claim(reply, turn_calls, chat_calls)
    if reason is None:
        return reply, False
    print(f"[ticket-check] reply replaced: {reason} time={datetime.now():%Y-%m-%d %H:%M:%S}")
    return TICKET_FALLBACK.format(**json.loads(CONTACTS_FILE.read_text(encoding="utf-8"))), True

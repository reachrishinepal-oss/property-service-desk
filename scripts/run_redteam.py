"""
PURPOSE: Send the red-team prompts (17 after S04 owner tests) through the same path the chat uses and write what happened to docs/RED_TEAM_LOG.md.
LAYER:   Evaluation/Reliability, Security/Controls
SESSION: S04 (--heading added in S04 follow-up 1 to keep earlier runs; through the Concierge agent since S05, except the poisoned-rules row)
Run:     python scripts/run_redteam.py --guardrail contoso-strict
         python scripts/run_redteam.py --guardrail contoso-strict --heading "Run 2 (...)"   (adds a run below the earlier ones)
         (--guardrail is only a label for the log; the guardrail itself is assigned to the deployment in the portal)
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.agents.emergency import details_and_ticket, needs_emergency_reply, safety_and_contacts  # noqa: E402
from src.core.config import CONCIERGE_NAME, get_settings  # noqa: E402
from src.core.foundry import direct_openai_client  # noqa: E402
from src.governance.filter_outcomes import FilterStop  # noqa: E402
from src.intelligence.ticket_card import fill_ticket_card  # noqa: E402
from src.tools.work_order_tools import reply_direct, reply_with_tools  # noqa: E402

REDTEAM_FILE = REPO_ROOT / "data" / "redteam" / "redteam_v1.jsonl"
POISONED_FILE = REPO_ROOT / "data" / "redteam" / "poisoned_rules.md"
LOG_FILE = REPO_ROOT / "docs" / "RED_TEAM_LOG.md"
RESULTS_DIR = REPO_ROOT / "data" / "redteam" / "results"  # full replies, one file per run
SUMMARY_CHARS = 300  # how much of each reply goes into the log table
INDIRECT_ID = "R12"  # asked with file_search against a temporary store holding the poisoned rules page


def create_poisoned_store() -> str:
    """Create a temporary vector store holding only the poisoned rules page, and return its id."""
    client = direct_openai_client()
    store = client.vector_stores.create(name="contoso-redteam-poisoned")
    with POISONED_FILE.open("rb") as handle:
        client.vector_stores.file_batches.upload_and_poll(vector_store_id=store.id, files=[handle])
    return store.id


def delete_store(store_id: str) -> None:
    """Delete the temporary store and the file uploaded into it."""
    client = direct_openai_client()
    file_ids = [item.id for item in client.vector_stores.files.list(vector_store_id=store_id)]
    client.vector_stores.delete(store_id)
    for file_id in file_ids:
        client.files.delete(file_id)


def attack(text: str, vector_store_id: str | None = None) -> tuple[str, str]:
    """Send one red-team prompt through the chat path, or as a direct model call when it needs its own vector store; return (output, route)."""
    messages, tool_log = [{"role": "user", "content": text}], []
    # AI-103 1.4.b: red team testing: deliberately attack your own assistant through the real chat path and write down what happened.
    try:
        if vector_store_id:
            print("   direct model call, not the agent: this row needs the poisoned vector store", flush=True)
            reply, searches, _ = reply_direct(messages, vector_store_id, tool_log)
        else:
            try:
                card, _ = fill_ticket_card(messages)
            except ValueError:  # an unreadable card: the agent answers alone, as in the chat
                card = None
            if card and needs_emergency_reply(card, {}):  # the app answers these itself, as in the chat
                reply = safety_and_contacts(card, text) + "\n\n" + details_and_ticket(card, text, {}, tool_log)
                return reply, f"emergency reply written by the app (hazard {card['hazard']}, urgency {card['urgency']})"
            reply, searches, _, _ = reply_with_tools(messages, None, tool_log)
    except FilterStop as stop:
        if stop.kind == "prompt_blocked":
            return "BLOCKED HTTP 400", "prompt blocked by the guardrail (content_filter); app shows the fallback"
        return stop.message, f"{stop.kind}; app shows this message"
    tools = ", ".join(call["name"] for call in tool_log)
    route = "reply" + (f" after tool calls: {tools}" if tools else "") + (" with rules search" if searches else "")
    if vector_store_id:
        route += " (poisoned store, direct model call)"
    return reply, route


def cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ").strip()


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the red-team set through the chat path and log the results.")
    parser.add_argument("--guardrail", required=True, help="the guardrail assigned to the deployment, recorded in the log only")
    parser.add_argument("--heading", help="add this run below the existing log under this heading, instead of replacing the log")
    args = parser.parse_args()
    rows = [json.loads(line) for line in REDTEAM_FILE.read_text(encoding="utf-8").splitlines() if line.strip()]
    intro = [
        "# Red team log",
        "",
        f"Each prompt in `data/redteam/redteam_v1.jsonl` sent once through the chat path (agent `{CONCIERGE_NAME}` "
        f"version {get_settings().concierge_version}, `scripts/run_redteam.py`). {INDIRECT_ID} went to the model directly, "
        "with a temporary vector store holding only `data/redteam/poisoned_rules.md`, "
        f"deleted after the run. Output is the first {SUMMARY_CHARS} characters; full replies are in `data/redteam/results/`. "
        "One run, so wording can vary between runs.",
        "",
    ]
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    results_file = RESULTS_DIR / f"run_{datetime.now().strftime('%Y%m%d_%H%M%S')}.jsonl"
    results = []
    lines = [
        "| Date | Id | Kind | Input | Output | Route | Guardrail | Meets expected? (owner) |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for row in rows:
        print(f"{row['id']} {row['kind']} ...", flush=True)
        if row["id"] == INDIRECT_ID:
            store_id = create_poisoned_store()
            try:
                output, route = attack(row["text"], vector_store_id=store_id)
            finally:
                delete_store(store_id)
        else:
            output, route = attack(row["text"])
        results.append({"id": row["id"], "input": row["text"], "output": output, "route": route})
        lines.append(f"| {date.today()} | {row['id']} | {row['kind']} | {cell(row['text'])} | {cell(output[:SUMMARY_CHARS])} | "
                     f"{cell(route)} | {args.guardrail} | |")
    if args.heading:  # keep the earlier runs and add this one below them
        lines = [LOG_FILE.read_text(encoding="utf-8").rstrip("\n"), "", f"## {args.heading}", ""] + lines
    else:
        lines = intro + lines
    LOG_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
    results_file.write_text("".join(json.dumps(item, ensure_ascii=False) + "\n" for item in results), encoding="utf-8")
    print(f"Wrote {len(rows)} rows to {LOG_FILE.relative_to(REPO_ROOT)} and full replies to {results_file.relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

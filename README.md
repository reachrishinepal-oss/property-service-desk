# Property Service Desk (working name)

An AI service desk for residential property managers in the GCC, built on Microsoft Foundry. Residents report problems by chat, voice or photo in Arabic or English; AI agents triage the issue, check the lease, raise and approve work orders, and keep the resident updated.

**Status:** v0.2 released. Built in public, one release per sprint.
**Demo client:** Contoso Living, a fictional property manager in Dubai. All data in this repository is synthetic.

## The problem (demo scenario)

Residents report leaks, AC faults and noise through calls, chat apps, email and the front desk, in two languages, often with photos. Staff re-type each request, check the lease to see who pays, call contractors for quotes and chase approvals by email. Requests get lost and residents repeat themselves.

## What it does now

- v0.2: a resident chats with the service desk over several turns through a model deployed in Microsoft Foundry; each reply arrives whole, not streamed (every turn goes through the tool loop, so the app may run functions between model calls), and shows the input tokens for that turn, and a ticket preview card beside the chat (category, urgency, building, unit number, summary since S04) updates after every reply.
- v0.2 (S03): the assistant can check a unit exists (it never reveals who lives there) and raise a real ticket in a mock work-order system (SQLite, 5 invented buildings, 60 units, each unit identified by its building and unit number). The app checks every argument before anything is written, and each reply lists its tool calls in a "Tool calls" panel.
- v0.2 (S03): community-rules and repair-time questions are answered from two synthetic documents (`data/rules/`) through file_search, and each reply shows the queries and retrieved passages with their scores in a "Rules searched" panel. The rules store is the one named in `VECTOR_STORE_ID` when the agent version is saved.
- v0.2 (S03): a "Manager question" box in the sidebar (demo, no sign-in yet) answers questions over the synthetic tickets with code_interpreter, shows the Python the model ran, and for the built-in test question shows the true values computed in plain pandas beside it.
- v0.2 (S04): triage prompt v2 reads one shared triage policy (`src/intelligence/triage_policy.md`), also used by the chat and the ticket card; on ai103model1 it scored 17 of 20 on a held-out set against 15 for v1 (16 against 15 on the S01 answer key), at about 4.7 times the input tokens (`docs/EVAL_COMPARISON.md`). The deployment runs behind a custom guardrail, contoso-strict; when it blocks a message or cuts a reply, the resident sees a plain fallback message instead of an error. The red-team log holds 14 prompts run through the chat path plus three owner tests in the real app (`docs/RED_TEAM_LOG.md`, `python scripts/run_redteam.py --guardrail contoso-strict`), and the harms map lists 11 harms with their status (`docs/HARMS_MAP.md`).
- In progress for v0.3 (S05): the resident chat runs through a Foundry prompt agent, `contoso-concierge`, defined in code (`src/agents/concierge.py`) with three tools (get_resident, create_ticket, file_search) and pinned to one saved version. When `SEARCH_ENDPOINT` and `LEASE_KB_CONNECTION` are set as the version is saved, it also gets a lease knowledge tool: a Foundry IQ knowledge base over 30 synthetic lease clauses (`data/leases/`), with the building and clause named in the answer. Each chat is one Foundry conversation. If a reply claims a ticket that no create_ticket call returned, or the work-order system fails, the resident sees a fixed message with contact numbers instead (`src/governance/ticket_claims.py`).
- In progress for v0.3 (S05): the ticket card is read before the agent is called. If it shows an emergency, the app answers with fixed text in a fixed order (do this now, who to call, your details, ticket number), raises the emergency ticket itself once the unit is known, and writes a simulated alert for the security desk and the building manager (`src/agents/emergency.py`). A message stopped by the safety filter also gets the contact numbers.
- In progress for v0.3 (Lesson 16): an "Approvals" list in the sidebar (demo, no sign-in yet) shows work orders waiting for a manager, with Approve and Reject buttons. The rule is code, not a prompt: over AED 1,000, or when the resident pays (`src/governance/approval.py`). Requests come from `scripts/lesson16_2_pause_and_resume.py`; the chat does not create them yet.
- In progress for v0.3 (Lesson 18): after the emergency check, a front desk (`src/agents/front_desk.py`) hands messages that are only about money to a billing specialist, and everything else, or anything unclear, to the Concierge. Each reply shows "Answered by" under it.

## Known limits

- No sign-in: the assistant cannot tell who is asking, and the manager question box and the approval buttons are open to anyone using the app. An approval does not record who decided, or when.
- Alerts are simulated: they are rows in the mock work-order database, and no person is contacted. The alert is sent once, so it does not carry a unit the resident gives later.
- The security desk, community office and building manager numbers in `data/contacts.json` are placeholders.
- The billing specialist cannot see accounts and does not notify anyone: it says the billing team will check, but no message reaches a billing team yet. That it promises no money or dates is an instruction to the model, not a check in code.
- Emergency detection is a model classification and can be wrong in both directions (see `docs/SERVICE_CHOICES.md`).
- The Arabic emergency lines are not reviewed by a native speaker.
- The ticket-claim check reads English only; a false claim in Arabic is not caught.
- Other open and partly mitigated harms, and the accepted R14 instruction leak, are listed in `docs/HARMS_MAP.md` and `docs/RELEASE_v0.2.md`.

## Roadmap

| Release | Adds |
|---|---|
| v0.1 Hello resident | The app talks to a Foundry model deployment with keyless sign-in |
| v0.2 Answers residents | Multi-turn chat, triage card, tools on a mock work-order system, cited rules, guardrails, evaluation |
| v0.3 Agents that act | Foundry agents, lease search with citations, MCP and A2A, approval workflow, multi-agent handoff |
| v0.4 Speaks Arabic and English | PII redaction, tone escalation, voice notes, translation, a real-time voice line |
| v0.5 Sees and shows | Photo and video triage, invoice and lease extraction, listing images and teaser videos with AI disclosure |
| v1.0 Portfolio ready | Tracing, agent evaluation in CI, demo video, architecture and decision records |

## Architecture

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Run it locally

Requirements: Python 3.13, the Azure CLI, and access to a Microsoft Foundry project with a chat model deployment.

```bash
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env      # then fill in your project endpoint and deployment name
az login
python scripts/check_setup.py   # every line should say OK
python scripts/save_concierge.py   # saves the chat agent; copy the line it prints to .env
streamlit run src/ui/app.py
```

## Built with (so far)

Microsoft Foundry, the Foundry SDK, Azure Identity, Streamlit. Each release adds to this list.
